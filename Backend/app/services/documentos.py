import os
import tempfile
from pathlib import Path
from shutil import copyfileobj
from fastapi import HTTPException, UploadFile, status
from markitdown import MarkItDown
from app.core.settings import get_settings
from app.rag.ingestion.nombres import normalizar_area, nombre_archivo_seguro
from app.rag.ingestion.loader import (
    IngestionConflictError,
    IngestionError,
    IngestionUnavailableError,
    IngestionValidationError,
    documento_id_para,
    ingerir_texto_markdown,
)
from app.services.base_documental import programar_guardado_copia

DIRECTORIO_RAG = get_settings().documentos_dir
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
    documento_id = documento_id_para(area, filename)

    area_directorio = DIRECTORIO_RAG / area
    area_directorio.mkdir(parents=True, exist_ok=True)

    nombre_md = f"{nombre_archivo_seguro(nombre_base)}__{documento_id[:8]}.md"
    file_path_md = area_directorio / nombre_md
    resultado_conversion = convertir_a_markdown(file, file_path_md, ext)
    texto_completo = resultado_conversion["texto_contenido"]

    # Copia del Markdown a ../BaseDocumental/<area>/ en segundo plano. Cualquier
    # fallo se registra en logs y no interrumpe la ingesta principal.
    programar_guardado_copia(texto_completo, filename, area)

    try:
        # Mismo pipeline que usa la inicialización automática al arrancar.
        resultado = ingerir_texto_markdown(
            texto_completo,
            area=area,
            fuente=filename,
            documento_id=documento_id,
            token=token,
        )
    except IngestionValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except IngestionConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except IngestionUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except IngestionError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc

    return {
        "documento_id": resultado.documento_id,
        "coleccion": resultado.coleccion,
        "chunks": resultado.chunks,
        "embedding_model": resultado.embedding_model,
        "embedding_dim": resultado.embedding_dim,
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
