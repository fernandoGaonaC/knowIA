"""Utilidades comunes sin dependencias del dominio.

Se mantienen aquí para que retrieval, configuración y otros módulos compartan
la misma implementación en lugar de duplicar lecturas de entorno o
normalizaciones de texto.
"""

from __future__ import annotations

import os
import unicodedata


def leer_entero_env(nombre: str, default: int) -> int:
    """Lee una variable de entorno entera; usa ``default`` si no es válida."""
    valor = os.getenv(nombre)
    if valor is None or not valor.strip():
        return default
    try:
        return int(valor)
    except ValueError:
        return default


def leer_float_env(nombre: str, default: float) -> float:
    """Lee una variable de entorno decimal; usa ``default`` si no es válida."""
    valor = os.getenv(nombre)
    if valor is None or not valor.strip():
        return default
    try:
        return float(valor)
    except ValueError:
        return default


def normalizar_texto(texto: str) -> str:
    """Pasa el texto a minúsculas y elimina tildes/diacríticos."""
    descompuesto = unicodedata.normalize("NFKD", texto.lower())
    return "".join(
        caracter for caracter in descompuesto
        if not unicodedata.combining(caracter)
    )
