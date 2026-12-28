from __future__ import annotations
import os
from functools import lru_cache
from langchain_ollama import OllamaEmbeddings
from app.core.config import obtener_config_rag

_config = obtener_config_rag()

DEFAULT_MODEL = _config.embeddings.model
# En Docker la URL interna de Ollama se inyecta desde docker-compose.
DEFAULT_BASE_URL = (
    os.getenv("OLLAMA_BASE_URL") or _config.embeddings.base_url
).strip().rstrip("/")
DEFAULT_DOCUMENT_PREFIX = _config.embeddings.document_prefix
DEFAULT_QUERY_PREFIX = _config.embeddings.query_prefix

class EmbeddingsError(RuntimeError):
    """Error controlado al generar embeddings."""


class SesionExpiradaError(EmbeddingsError):
    """Se conserva para el flujo de sesión; los embeddings son locales."""


@lru_cache(maxsize=1)
def obtener_modelo_embeddings() -> str:
    return DEFAULT_MODEL


@lru_cache(maxsize=1)
def obtener_embeddings() -> OllamaEmbeddings:
    return OllamaEmbeddings(
        model=obtener_modelo_embeddings(),
        base_url=DEFAULT_BASE_URL.rstrip("/"),
    )

def _error_conexion(exc: Exception) -> EmbeddingsError:
    base_url = DEFAULT_BASE_URL
    modelo = obtener_modelo_embeddings()
    return EmbeddingsError(
        f"No se pudieron generar embeddings con Ollama (modelo '{modelo}' en "
        f"'{base_url}'). Verifica que Ollama esté corriendo y que el modelo "
        f"esté descargado con 'ollama pull {modelo}'. Detalle: {exc}"
    )

def embeber_chunks(
    textos: list[str],
    token: str | None = None,
    batch_size: int = 32,
) -> list[list[float]]:
    """Genera un vector por chunk, en lotes, usando el prefijo de documento.

    ``token`` se mantiene por compatibilidad con las llamadas existentes: los
    embeddings son locales y no consumen credenciales de GitHub.
    """
    if not textos:
        return []

    entradas = [f"{DEFAULT_DOCUMENT_PREFIX}{texto}" for texto in textos]
    embeddings = obtener_embeddings()
    vectores: list[list[float]] = []

    try:
        for inicio in range(0, len(entradas), batch_size):
            lote = entradas[inicio : inicio + batch_size]
            vectores.extend(embeddings.embed_documents(lote))
    except Exception as exc:  # noqa: BLE001 - se traduce a un error de dominio
        raise _error_conexion(exc) from exc

    if len(vectores) != len(textos):
        raise EmbeddingsError(
            f"Ollama devolvió {len(vectores)} vectores para {len(textos)} chunks."
        )

    return vectores


def embeber_consulta(texto: str, token: str | None = None) -> list[float]:
    """Genera el vector de una pregunta usando el prefijo de consulta.

    ``token`` se mantiene por compatibilidad: los embeddings son locales.
    """
    try:
        return obtener_embeddings().embed_query(f"{DEFAULT_QUERY_PREFIX}{texto}")
    except Exception as exc:  # noqa: BLE001 - se traduce a un error de dominio
        raise _error_conexion(exc) from exc


def validar_dimension(vector: list[float]) -> int:
    """Devuelve la dimensión real y la compara con config.yaml."""
    dimension = len(vector)
    if dimension == 0:
        raise EmbeddingsError("Ollama devolvió un vector vacío.")

    esperada_int = _config.embeddings.dimension
    if esperada_int is None:
        return dimension

    if esperada_int != dimension:
        raise EmbeddingsError(
            f"La dimensión configurada ({esperada_int}) no coincide con la dimensión real "
            f"{dimension} del modelo '{obtener_modelo_embeddings()}'. "
            "Corrige config.yaml o cambia de modelo y reindexa."
        )

    return dimension
