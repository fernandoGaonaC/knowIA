"""Copia de los Markdown convertidos a la carpeta BaseDocumental.

Cada documento se guarda en ``../BaseDocumental/<area>/<nombre_original>.md``
respecto a la raíz del repositorio (un nivel por encima del repo). El guardado
se ejecuta en un hilo del pool para no bloquear ni interrumpir el pipeline de
ingesta: cualquier error queda registrado en logs y se ignora.
"""

from __future__ import annotations

import logging
import os
import re
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from pathlib import Path

from app.core.settings import Settings, get_settings
from app.rag.ingestion.nombres import normalizar_area

logger = logging.getLogger(__name__)

_CARACTERES_INVALIDOS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_NOMBRES_RESERVADOS_WINDOWS = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
_LONGITUD_MAXIMA_TALLO = 180

# Un pool pequeno basta: el guardado es E/S local y se hace en segundo plano.
_EXECUTOR = ThreadPoolExecutor(
    max_workers=2,
    thread_name_prefix="base-documental",
)


def nombre_markdown_original(filename: str) -> str:
    """Devuelve el nombre original saneado con extensión ``.md``.

    Conserva el nombre visible (incluidos acentos y puntos internos), pero
    elimina componentes de ruta y caracteres no válidos en sistemas de
    archivos para evitar escapes del directorio de destino.
    """
    nombre = filename.replace("\\", "/").split("/")[-1]
    tallo = os.path.splitext(nombre)[0]
    tallo = _CARACTERES_INVALIDOS.sub("_", tallo).strip(" .")
    if not tallo:
        tallo = "documento"
    if tallo.upper() in _NOMBRES_RESERVADOS_WINDOWS:
        tallo = f"_{tallo}"
    if len(tallo) > _LONGITUD_MAXIMA_TALLO:
        tallo = tallo[:_LONGITUD_MAXIMA_TALLO].rstrip(" .") or "documento"
    return f"{tallo}.md"


def guardar_copia_markdown(
    contenido: str,
    filename: str,
    area: str,
    *,
    directorio: Path | None = None,
    settings: Settings | None = None,
) -> Path | None:
    """Guarda ``contenido`` en ``BaseDocumental/<area>/<nombre>.md``.

    La escritura es atómica (temporal + ``os.replace``) para no dejar archivos
    a medias si hay subidas concurrentes. Nunca lanza excepciones: devuelve la
    ruta guardada o ``None`` si algo falló (el error se registra en logs).
    """
    ruta_temporal: Path | None = None
    try:
        base = (
            Path(directorio)
            if directorio is not None
            else (settings or get_settings()).base_documental_dir
        )
        carpeta_area = base / normalizar_area(area)
        carpeta_area.mkdir(parents=True, exist_ok=True)

        destino = carpeta_area / nombre_markdown_original(filename)
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=carpeta_area,
            prefix=".tmp-",
            suffix=".md",
            delete=False,
        ) as temporal:
            ruta_temporal = Path(temporal.name)
            temporal.write(contenido)

        os.replace(ruta_temporal, destino)
        ruta_temporal = None
        logger.info(
            "base_documental.guardado archivo=%s area=%s ruta=%s",
            filename,
            area,
            destino,
        )
        return destino
    except Exception:  # noqa: BLE001 - el guardado no debe tumbar el pipeline
        logger.exception(
            "base_documental.error_guardado archivo=%s area=%s",
            filename,
            area,
        )
        return None
    finally:
        if ruta_temporal is not None:
            with suppress(OSError):
                ruta_temporal.unlink()


def programar_guardado_copia(
    contenido: str,
    filename: str,
    area: str,
    *,
    directorio: Path | None = None,
) -> None:
    """Agenda la copia del Markdown en segundo plano sin bloquear al llamador.

    Se usa un ``ThreadPoolExecutor`` en lugar de ``asyncio.create_task`` porque
    el endpoint de subida es síncrono y corre en un hilo del threadpool de
    Starlette, sin event loop propio.
    """
    try:
        _EXECUTOR.submit(
            guardar_copia_markdown,
            contenido,
            filename,
            area,
            directorio=directorio,
        )
    except Exception:  # noqa: BLE001 - ni siquiera agendar puede afectar la subida
        logger.exception(
            "base_documental.error_programacion archivo=%s area=%s",
            filename,
            area,
        )
