"""Pipeline de ingesta reutilizable y carga de documentos Markdown.

Este módulo concentra la lógica que comparten la carga vía endpoint
(``app.services.documentos``) y la inicialización automática al arrancar
(``app.services.startup_bootstrap``): escaneo de archivos, fragmentación,
embeddings, creación de la colección y upsert en Qdrant. Así se evita
duplicar el pipeline (DRY).
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Protocol, Sequence

from app.rag.chunking.chunker import cortadorDocumento
from app.rag.embeddings.embedder import (
    EmbeddingsError,
    SesionExpiradaError,
    embeber_chunks,
    obtener_modelo_embeddings,
    validar_dimension,
)
from app.rag.ingestion.nombres import normalizar_area
from app.rag.retrieval.retriever import _colecciones_compatibles
from app.rag.vectordb.vector_store import (
    agregar_vectores,
    crear_coleccion,
    eliminar_chunks_sobrantes,
    nombre_coleccion,
)

logger = logging.getLogger(__name__)


class IngestionError(RuntimeError):
    """Error controlado del pipeline de ingesta."""


class IngestionValidationError(IngestionError):
    """El contenido del documento no es válido para indexar."""


class IngestionConflictError(IngestionError):
    """La colección existente es incompatible con el modelo actual."""


class IngestionUnavailableError(IngestionError):
    """Falló una dependencia externa (Ollama o Qdrant)."""


@dataclass(frozen=True, slots=True)
class ResultadoIngesta:
    documento_id: str
    fuente: str
    area: str
    coleccion: str
    chunks: int
    embedding_model: str
    embedding_dim: int


@dataclass(frozen=True, slots=True)
class FalloIngesta:
    archivo: Path
    error: str


@dataclass(frozen=True, slots=True)
class ResumenIngesta:
    """Resultado agregado de una ingesta por lotes."""

    procesados: tuple[ResultadoIngesta, ...] = ()
    fallidos: tuple[FalloIngesta, ...] = ()

    @property
    def total(self) -> int:
        return len(self.procesados) + len(self.fallidos)


class IngestionPipeline(Protocol):
    """Contrato mínimo que consume el servicio de arranque.

    Al depender de este protocolo (y no de una implementación concreta), el
    coordinador de arranque se puede probar con dobles y la lógica de ingesta
    permanece desacoplada.
    """

    def ingerir_archivos(self, archivos: Sequence[Path]) -> ResumenIngesta:
        """Indexa los archivos indicados y devuelve el resumen del lote."""
        ...


def escanear_archivos_markdown(directorio: Path) -> list[Path]:
    """Devuelve los ``.md`` del directorio de forma recursiva y ordenada.

    Es una operación de disco, por lo que el coordinador de arranque la
    ejecuta con ``asyncio.to_thread`` para no bloquear el event loop.
    """
    if not directorio.exists():
        logger.warning("startup.archivos.directorio_inexistente ruta=%s", directorio)
        return []
    if not directorio.is_dir():
        logger.warning("startup.archivos.ruta_no_es_directorio ruta=%s", directorio)
        return []

    return sorted(
        archivo
        for archivo in directorio.rglob("*")
        if archivo.is_file() and archivo.suffix.lower() == ".md"
    )


def documento_id_para(area: str, fuente: str) -> str:
    """ID estable por área + fuente para reindexar sin duplicar puntos."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{area}:{fuente}"))


def ingerir_texto_markdown(
    texto: str,
    *,
    area: str,
    fuente: str,
    documento_id: str | None = None,
    token: str | None = None,
    metadatos_extra: Mapping[str, Any] | None = None,
) -> ResultadoIngesta:
    """Indexa un documento de texto plano/Markdown completo.

    Es la pieza compartida por la subida de archivos, la carga local y la
    sincronización de actas de Obsidian. ``metadatos_extra`` permite añadir
    campos de dominio (por ejemplo el frontmatter YAML de un acta) al payload
    de cada chunk sin alterar los campos base del pipeline. Lanza subclases de
    ``IngestionError`` para que cada adaptador (HTTP o arranque) traduzca el
    fallo a su propio modelo de errores.
    """
    try:
        area_normalizada = normalizar_area(area)
    except ValueError as exc:
        raise IngestionValidationError(str(exc)) from exc

    if not texto or not texto.strip():
        raise IngestionValidationError("El documento no contiene texto extraíble.")

    chunks = [chunk for chunk in cortadorDocumento(texto) if chunk.strip()]
    if not chunks:
        raise IngestionValidationError(
            "No se generaron fragmentos de texto para indexar."
        )

    try:
        vectores = embeber_chunks(chunks, token)
    except SesionExpiradaError as exc:
        raise IngestionUnavailableError(str(exc)) from exc
    except EmbeddingsError as exc:
        raise IngestionUnavailableError(str(exc)) from exc

    if not vectores:
        raise IngestionUnavailableError(
            "El modelo de embeddings no devolvió vectores para el documento."
        )

    try:
        dimension = validar_dimension(vectores[0])
    except EmbeddingsError as exc:
        raise IngestionUnavailableError(str(exc)) from exc

    coleccion = nombre_coleccion(area_normalizada, dimension)
    try:
        crear_coleccion(coleccion, dimension)
    except RuntimeError as exc:
        raise IngestionConflictError(str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - dependencia externa
        raise IngestionUnavailableError(
            f"No se pudo preparar la colección en Qdrant: {exc}"
        ) from exc

    identificador = documento_id or documento_id_para(area_normalizada, fuente)
    hash_documento = hashlib.sha256(texto.encode("utf-8")).hexdigest()
    modelo = obtener_modelo_embeddings()

    ids = [
        str(uuid.uuid5(uuid.NAMESPACE_URL, f"{identificador}:{indice}"))
        for indice in range(len(chunks))
    ]
    campos_reservados = {
        "documento_id",
        "area_id",
        "fuente",
        "filename",
        "chunk_index",
        "texto",
        "hash",
        "content_hash",
        "embedding_model",
        "embedding_dim",
    }
    extras = {
        str(clave): valor
        for clave, valor in (metadatos_extra or {}).items()
        if str(clave) not in campos_reservados
    }
    payloads = [
        {
            "documento_id": identificador,
            "area_id": area_normalizada,
            "fuente": fuente,
            "filename": fuente,
            "chunk_index": indice,
            "texto": chunk,
            "hash": hash_documento,
            "content_hash": hash_documento,
            "embedding_model": modelo,
            "embedding_dim": dimension,
            **extras,
        }
        for indice, chunk in enumerate(chunks)
    ]

    try:
        agregar_vectores(coleccion, vectores, payloads, ids=ids)
        eliminar_chunks_sobrantes(coleccion, identificador, len(chunks))
        _colecciones_compatibles.cache_clear()
    except Exception as exc:  # noqa: BLE001 - dependencia externa
        raise IngestionUnavailableError(
            f"No se pudieron guardar los vectores en Qdrant: {exc}"
        ) from exc

    logger.info(
        "ingesta.documento_indexado area=%s fuente=%s documento_id=%s "
        "chunks=%d coleccion=%s",
        area_normalizada,
        fuente,
        identificador,
        len(chunks),
        coleccion,
    )
    return ResultadoIngesta(
        documento_id=identificador,
        fuente=fuente,
        area=area_normalizada,
        coleccion=coleccion,
        chunks=len(chunks),
        embedding_model=modelo,
        embedding_dim=dimension,
    )


class LocalMarkdownIngestionPipeline:
    """Adaptador del pipeline para archivos ``.md`` de un directorio local.

    El área se deduce de la primera carpeta dentro del directorio configurado
    (por ejemplo ``data/actas/foo.md`` -> ``actas``). Los archivos que
    están en la raíz usan el área por defecto.
    """

    def __init__(self, raiz: Path, area_por_defecto: str = "documentacion") -> None:
        self._raiz = raiz.resolve()
        self._area_por_defecto = area_por_defecto

    def _ruta_relativa(self, archivo: Path) -> Path:
        try:
            return archivo.resolve().relative_to(self._raiz)
        except ValueError:
            return Path(archivo.name)

    def _area(self, archivo: Path) -> str:
        relativa = self._ruta_relativa(archivo)
        candidata = (
            relativa.parts[0]
            if len(relativa.parts) > 1
            else self._area_por_defecto
        )
        try:
            return normalizar_area(candidata)
        except ValueError:
            return normalizar_area(self._area_por_defecto)

    def ingerir_archivos(self, archivos: Sequence[Path]) -> ResumenIngesta:
        procesados: list[ResultadoIngesta] = []
        fallidos: list[FalloIngesta] = []

        for archivo in archivos:
            try:
                texto = archivo.read_text(encoding="utf-8")
                area = self._area(archivo)
                relativa = self._ruta_relativa(archivo)
                resultado = ingerir_texto_markdown(
                    texto,
                    area=area,
                    fuente=archivo.name,
                    documento_id=documento_id_para(area, str(relativa)),
                )
                procesados.append(resultado)
            except (OSError, UnicodeDecodeError) as exc:
                logger.error(
                    "ingesta.local.archivo_ilegible archivo=%s error=%s",
                    archivo,
                    exc,
                )
                fallidos.append(FalloIngesta(archivo=archivo, error=str(exc)))
            except IngestionError as exc:
                logger.error(
                    "ingesta.local.archivo_fallido archivo=%s error=%s",
                    archivo,
                    exc,
                )
                fallidos.append(FalloIngesta(archivo=archivo, error=str(exc)))
            except Exception as exc:  # noqa: BLE001 - un archivo no debe frenar el lote
                logger.exception(
                    "ingesta.local.error_inesperado archivo=%s",
                    archivo,
                )
                fallidos.append(FalloIngesta(archivo=archivo, error=str(exc)))

        return ResumenIngesta(
            procesados=tuple(procesados),
            fallidos=tuple(fallidos),
        )
