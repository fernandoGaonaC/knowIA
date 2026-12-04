"""Utilidades para normalizar áreas y nombres de archivo."""

import re
import unicodedata


def normalizar_ascii(texto: str) -> str:
    return (
        unicodedata.normalize("NFKD", texto)
        .encode("ascii", "ignore")
        .decode("ascii")
    )


def normalizar_area(areas: str) -> str:
    area = re.sub(
        r"[^a-z0-9]+",
        "_",
        normalizar_ascii(areas.lower().strip()),
    ).strip("_")
    if not area:
        raise ValueError("Indica un área válida para el documento.")
    if len(area) > 80:
        raise ValueError("El área no puede superar los 80 caracteres.")
    return area


def nombre_archivo_seguro(nombre: str) -> str:
    limpio = re.sub(
        r"[^A-Za-z0-9._-]+",
        "_",
        normalizar_ascii(nombre),
    ).strip("._")
    return limpio or "documento"
