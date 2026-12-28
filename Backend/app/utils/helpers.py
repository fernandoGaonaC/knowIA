"""Utilidades comunes sin dependencias del dominio.

Se mantienen aquí para que retrieval, configuración y otros módulos compartan
la misma implementación en lugar de duplicar lecturas de entorno o
normalizaciones de texto.
"""

from __future__ import annotations

import unicodedata


def normalizar_texto(texto: str) -> str:
    """Pasa el texto a minúsculas y elimina tildes/diacríticos."""
    descompuesto = unicodedata.normalize("NFKD", texto.lower())
    return "".join(
        caracter for caracter in descompuesto
        if not unicodedata.combining(caracter)
    )
