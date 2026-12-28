"""Sincronización de actas locales de Obsidian con la base vectorial Qdrant.

Reutiliza el pipeline de ingesta existente (``ingerir_texto_markdown``) para
compartir modelo de embeddings, dimensión, colección y estructura base del
payload. La sincronización es idempotente: usa el SHA-256 del contenido para
omitir actas sin cambios y reindexar las nuevas o modificadas.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from app.core.settings import Settings, get_settings
from app.rag.ingestion.loader import (
    IngestionError,
    documento_id_para,
    ingerir_texto_markdown,
)
from app.rag.ingestion.nombres import normalizar_area
from app.rag.vectordb import vector_store
from app.services.base_documental import guardar_copia_markdown

logger = logging.getLogger(__name__)

AREA_ACTAS = "actas_desarrollo"
AREA_BASE_DOCUMENTAL_ACTAS = "desarrollo"
_PREFIJO_COLECCION_ACTAS = f"{normalizar_area(AREA_ACTAS)}__"
_CAMPOS_FRONTMATTER = ("proyecto", "fecha", "autores", "ramas", "tipo")
_FRONTMATTER_RE = re.compile(
    r"\A\ufeff?---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)",
    re.DOTALL,
)


@dataclass(frozen=True, slots=True)
class ResumenSyncActas:
    """Resultado de una sincronización de la carpeta de actas."""

    procesadas: tuple[str, ...] = ()
    omitidas: tuple[str, ...] = ()
    fallidas: tuple[tuple[str, str], ...] = ()

    @property
    def total(self) -> int:
        return len(self.procesadas) + len(self.omitidas) + len(self.fallidas)


def _json_seguro(valor: Any) -> Any:
    """Convierte valores YAML (fechas incluidas) a tipos serializables en JSON."""
    if valor is None or isinstance(valor, (str, int, float, bool)):
        return valor
    if isinstance(valor, (list, tuple, set)):
        return [_json_seguro(elemento) for elemento in valor]
    if isinstance(valor, dict):
        return {str(clave): _json_seguro(elemento) for clave, elemento in valor.items()}
    if hasattr(valor, "isoformat"):
        try:
            return valor.isoformat()
        except (TypeError, ValueError):
            pass
    return str(valor)


def extraer_frontmatter(texto: str) -> dict[str, Any]:
    """Extrae los metadatos YAML del encabezado de un acta si existe."""
    coincidencia = _FRONTMATTER_RE.match(texto)
    if not coincidencia:
        return {}

    try:
        datos = yaml.safe_load(coincidencia.group(1))
    except yaml.YAMLError as exc:
        logger.warning("obsidian.actas.frontmatter_invalido error=%s", exc)
        return {}

    if not isinstance(datos, dict):
        return {}

    metadatos: dict[str, Any] = {}
    for clave in _CAMPOS_FRONTMATTER:
        if clave in datos:
            metadatos[clave] = _json_seguro(datos[clave])
    return metadatos


def calcular_content_hash(texto: str) -> str:
    """SHA-256 del contenido textual UTF-8 del acta."""
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def _filtro_campos(campos: dict[str, str]) -> dict[str, Any]:
    return {
        "must": [
            {"key": clave, "match": {"value": valor}}
            for clave, valor in campos.items()
        ]
    }


def _colecciones_actas() -> list[str]:
    colecciones = vector_store.client.get_collections().collections
    return [
        coleccion.name
        for coleccion in colecciones
        if coleccion.name.startswith(_PREFIJO_COLECCION_ACTAS)
    ]


def _acta_ya_indexada(
    nombre_archivo: str,
    content_hash: str,
    colecciones: list[str],
) -> bool:
    filtro = _filtro_campos(
        {"filename": nombre_archivo, "content_hash": content_hash}
    )
    for coleccion in colecciones:
        if not vector_store.client.collection_exists(coleccion):
            continue
        puntos, _ = vector_store.client.scroll(
            coleccion,
            filtro=filtro,
            limite=1,
            with_payload=False,
            with_vector=False,
        )
        if puntos:
            return True
    return False


def _eliminar_vectores_previos(
    nombre_archivo: str,
    colecciones: list[str],
) -> None:
    filtro = _filtro_campos({"filename": nombre_archivo})
    for coleccion in colecciones:
        if not vector_store.client.collection_exists(coleccion):
            continue
        vector_store.client.delete(coleccion, filtro)
        logger.debug(
            "obsidian.actas.vectores_previos_eliminados archivo=%s coleccion=%s",
            nombre_archivo,
            coleccion,
        )


def _escanear_actas(directorio: Path) -> list[Path]:
    if not directorio.exists():
        logger.info(
            "obsidian.actas.directorio_inexistente ruta=%s; sincronizacion omitida",
            directorio,
        )
        return []
    if not directorio.is_dir():
        logger.info(
            "obsidian.actas.ruta_no_es_directorio ruta=%s; sincronizacion omitida",
            directorio,
        )
        return []

    archivos = sorted(
        archivo
        for archivo in directorio.rglob("*")
        if archivo.is_file() and archivo.suffix.lower() == ".md"
    )
    if not archivos:
        logger.info(
            "obsidian.actas.sin_archivos_md ruta=%s; sincronizacion omitida",
            directorio,
        )
    return archivos


def _copiar_acta_a_base_documental(
    archivo: Path,
    configuracion: Settings,
) -> Path | None:
    """Copia un acta a ``BaseDocumental/desarrollo`` sin afectar el sync."""
    try:
        texto = archivo.read_text(encoding="utf-8")
        destino = guardar_copia_markdown(
            texto,
            archivo.name,
            AREA_BASE_DOCUMENTAL_ACTAS,
            directorio=configuracion.base_documental_dir,
        )
    except Exception:  # noqa: BLE001 - la copia nunca debe tumbar la sincronizacion
        logger.exception(
            "obsidian.actas.error_copia_base_documental archivo=%s", archivo
        )
        return None

    if destino is None:
        logger.error(
            "obsidian.actas.copia_base_documental_fallida archivo=%s destino=%s",
            archivo,
            configuracion.base_documental_dir / AREA_BASE_DOCUMENTAL_ACTAS,
        )
        return None

    logger.info(
        "obsidian.actas.copia_base_documental archivo=%s destino=%s",
        archivo,
        destino,
    )
    return destino


def sync_obsidian_actas(
    directorio: Path | str | None = None,
    *,
    settings: Settings | None = None,
) -> ResumenSyncActas:
    """Sincroniza las actas ``*.md`` de la bóveda local con Qdrant.

    Esta función es síncrona porque el pipeline de ingesta (lectura de disco,
    chunking, embeddings y Qdrant REST) es síncrono. El arranque de FastAPI la
    invoca mediante ``asyncio.to_thread`` para no bloquear el event loop.
    """
    configuracion = settings or get_settings()
    if directorio is None:
        ruta = configuracion.obsidian_actas_dir
    else:
        ruta = Path(directorio).expanduser()

    try:
        archivos = _escanear_actas(ruta)
    except OSError as exc:
        logger.exception("obsidian.actas.error_escaneo ruta=%s", ruta)
        return ResumenSyncActas(fallidas=((str(ruta), str(exc)),))

    if not archivos:
        return ResumenSyncActas()

    # Si las actas ya viven directamente en BaseDocumental/desarrollo, no hace
    # falta copiarlas sobre si mismas. Para fuentes externas (p. ej. una boveda
    # de Obsidian) se mantiene la copia local independiente de Qdrant.
    carpeta_desarrollo = (
        configuracion.base_documental_dir / AREA_BASE_DOCUMENTAL_ACTAS
    ).resolve()
    if ruta.resolve() != carpeta_desarrollo:
        for archivo in archivos:
            _copiar_acta_a_base_documental(archivo, configuracion)

    try:
        colecciones = _colecciones_actas()
    except Exception as exc:  # noqa: BLE001 - Qdrant puede estar iniciando
        logger.error(
            "obsidian.actas.qdrant_no_disponible error=%s; se omite la sincronizacion",
            exc,
        )
        return ResumenSyncActas(
            fallidas=tuple((archivo.name, str(exc)) for archivo in archivos)
        )

    procesadas: list[str] = []
    omitidas: list[str] = []
    fallidas: list[tuple[str, str]] = []

    for archivo in archivos:
        nombre = archivo.name
        try:
            texto = archivo.read_text(encoding="utf-8")
            content_hash = calcular_content_hash(texto)

            if _acta_ya_indexada(nombre, content_hash, colecciones):
                omitidas.append(nombre)
                logger.debug(
                    "obsidian.actas.omitida_sin_cambios archivo=%s", archivo
                )
                continue

            metadatos = extraer_frontmatter(texto)
            _eliminar_vectores_previos(nombre, colecciones)
            resultado = ingerir_texto_markdown(
                texto,
                area=AREA_ACTAS,
                fuente=nombre,
                documento_id=documento_id_para(AREA_ACTAS, nombre),
                metadatos_extra={
                    **metadatos,
                    "area": AREA_ACTAS,
                    "filename": nombre,
                    "content_hash": content_hash,
                },
            )
            if resultado.coleccion not in colecciones:
                colecciones.append(resultado.coleccion)
            procesadas.append(nombre)
            logger.info(
                "obsidian.actas.indexada archivo=%s coleccion=%s chunks=%d",
                archivo,
                resultado.coleccion,
                resultado.chunks,
            )
        except (OSError, UnicodeDecodeError) as exc:
            logger.error(
                "obsidian.actas.archivo_ilegible archivo=%s error=%s",
                archivo,
                exc,
            )
            fallidas.append((nombre, str(exc)))
        except IngestionError as exc:
            logger.error(
                "obsidian.actas.error_ingesta archivo=%s error=%s",
                archivo,
                exc,
            )
            fallidas.append((nombre, str(exc)))
        except Exception as exc:  # noqa: BLE001 - un acta no debe tumbar el lote
            logger.exception("obsidian.actas.error_inesperado archivo=%s", archivo)
            fallidas.append((nombre, str(exc)))

    logger.info(
        "obsidian.actas.sincronizacion_completada procesadas=%d omitidas=%d "
        "fallidas=%d directorio=%s",
        len(procesadas),
        len(omitidas),
        len(fallidas),
        ruta,
    )
    return ResumenSyncActas(
        procesadas=tuple(procesadas),
        omitidas=tuple(omitidas),
        fallidas=tuple(fallidas),
    )


async def sincronizar_actas_en_segundo_plano(
    directorio: Path | str | None = None,
) -> None:
    """Ejecuta la sincronización en un hilo sin bloquear el arranque de FastAPI."""
    try:
        resumen = await asyncio.to_thread(sync_obsidian_actas, directorio)
        logger.info(
            "obsidian.actas.tarea_finalizada procesadas=%d omitidas=%d fallidas=%d",
            len(resumen.procesadas),
            len(resumen.omitidas),
            len(resumen.fallidas),
        )
    except asyncio.CancelledError:
        raise
    except Exception:  # noqa: BLE001 - un fallo temporal nunca debe tumbar la API
        logger.exception("obsidian.actas.error_inesperado_en_segundo_plano")
