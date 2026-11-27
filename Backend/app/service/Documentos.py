import hashlib
import os
import tempfile
import uuid
from pathlib import Path
from shutil import copyfileobj
from fastapi import HTTPException, UploadFile, status
from markitdown import MarkItDown

from app.rag.embeddings import (
    EmbeddingsError,
    SesionExpiradaError,
    embeber_chunks,
    nombre_coleccion,
    obtener_modelo_embeddings,
    validar_dimension,
)
from app.rag.nombres import normalizar_area, nombre_archivo_seguro
from app.rag.retrieval import _colecciones_compatibles
from app.service.chunker import cortadorDocumento
from app.service.vector_store import (
    agregar_vectores,
    crear_coleccion,
    eliminar_chunks_sobrantes,
)

DIRECTORIO_RAG = Path("./documentos")
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}
parser = MarkItDown()


def _limpiar_area(areas: str) -> str:
    try:
        return normalizar_area(areas)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


def almacenar_Docs(file: UploadFile, areas: str, token: str) -> dict:
    filename = os.path.basename(file.filename or "archivo_sin_nombre")
    nombre_base, ext = os.path.splitext(filename)
    ext = ext.lower()

    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Archivo no permitido. Extensiones válidas: "
                f"{', '.join(sorted(ALLOWED_EXTENSIONS))}"
            ),
        )

    area = _limpiar_area(areas)
    # Identidad estable por área + nombre: re-subir el mismo archivo reemplaza
    # su contenido y permite borrar chunks viejos.
    documento_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{area}:{filename}"))

    area_directorio = DIRECTORIO_RAG / area
    area_directorio.mkdir(parents=True, exist_ok=True)

    nombre_md = f"{nombre_archivo_seguro(nombre_base)}__{documento_id[:8]}.md"
    file_path_md = area_directorio / nombre_md
    resultado_conversion = convertir_a_markdown(file, file_path_md, ext)
    texto_completo = resultado_conversion["texto_contenido"]

    if not texto_completo.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El documento no contiene texto extraíble.",
        )

    chunks = [chunk for chunk in cortadorDocumento(texto_completo) if chunk.strip()]
    if not chunks:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se generaron fragmentos de texto para indexar.",
        )

    try:
        vectores = embeber_chunks(chunks, token)
    except SesionExpiradaError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc
    except EmbeddingsError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    if not vectores:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="GitHub Models no devolvió vectores para los chunks del documento.",
        )

    try:
        dimension = validar_dimension(vectores[0])
    except EmbeddingsError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc

    coleccion = nombre_coleccion(area, dimension)
    try:
        crear_coleccion(coleccion, dimension)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except Exception as exc:  # noqa: BLE001 - dependencia externa
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"No se pudo preparar la colección en Qdrant: {exc}",
        ) from exc

    hash_documento = hashlib.sha256(texto_completo.encode("utf-8")).hexdigest()
    modelo = obtener_modelo_embeddings()

    ids = [
        str(uuid.uuid5(uuid.NAMESPACE_URL, f"{documento_id}:{indice}"))
        for indice in range(len(chunks))
    ]
    payloads = [
        {
            "documento_id": documento_id,
            "area_id": area,
            "fuente": filename,
            "chunk_index": indice,
            "texto": chunk,
            "hash": hash_documento,
            "embedding_model": modelo,
            "embedding_dim": dimension,
        }
        for indice, chunk in enumerate(chunks)
    ]

    try:
        agregar_vectores(coleccion, vectores, payloads, ids=ids)
        eliminar_chunks_sobrantes(coleccion, documento_id, len(chunks))
        _colecciones_compatibles.cache_clear()
    except Exception as exc:  # noqa: BLE001 - dependencia externa
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"No se pudieron guardar los vectores en Qdrant: {exc}",
        ) from exc

    return {
        "documento_id": documento_id,
        "coleccion": coleccion,
        "chunks": len(chunks),
        "embedding_model": modelo,
        "embedding_dim": dimension,
    }


def convertir_a_markdown(
    file: UploadFile,
    file_path_md: Path,
    extension: str,
) -> dict:
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=extension,
        ) as buffer:
            temp_path = Path(buffer.name)
            copyfileobj(file.file, buffer)

        resultado = parser.convert(str(temp_path))
        contenido_markdown = resultado.text_content

        with open(file_path_md, "w", encoding="utf-8") as destino:
            destino.write(contenido_markdown)

        return {
            "original_path": str(temp_path),
            "md_path": str(file_path_md),
            "texto_contenido": contenido_markdown,
        }
    except Exception as exc:  # noqa: BLE001 - se traduce a HTTP
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error al procesar o almacenar el archivo: {exc}",
        ) from exc
    finally:
        file.file.close()
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()
