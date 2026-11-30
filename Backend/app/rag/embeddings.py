import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from langchain_ollama import OllamaEmbeddings

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

# Los embeddings son locales (Ollama) para no invalidar los vectores ya
# indexados en Qdrant con `nomic-embed-text` (768 dimensiones).
DEFAULT_MODEL = "nomic-embed-text"
DEFAULT_BASE_URL = "http://localhost:11434"

DEFAULT_DOCUMENT_PREFIX = "search_document: "
DEFAULT_QUERY_PREFIX = "search_query: "


class EmbeddingsError(RuntimeError):
    """Error controlado al generar embeddings."""


class SesionExpiradaError(EmbeddingsError):
    """Se conserva para el flujo de sesión; los embeddings son locales."""


@lru_cache(maxsize=1)
def obtener_modelo_embeddings() -> str:
    return os.getenv("OLLAMA_EMBEDDINGS_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL


@lru_cache(maxsize=1)
def obtener_embeddings() -> OllamaEmbeddings:
    base_url = os.getenv("OLLAMA_BASE_URL", DEFAULT_BASE_URL).rstrip("/")
    return OllamaEmbeddings(
        model=obtener_modelo_embeddings(),
        base_url=base_url,
    )


def _prefijo(variable: str, default: str) -> str:
    valor = os.getenv(variable)
    return default if valor is None else valor


def _error_conexion(exc: Exception) -> EmbeddingsError:
    base_url = os.getenv("OLLAMA_BASE_URL", DEFAULT_BASE_URL)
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

    `token` se mantiene por compatibilidad con las llamadas existentes: los
    embeddings son locales y no consumen credenciales de GitHub.
    """
    if not textos:
        return []

    prefijo = _prefijo("EMBEDDINGS_DOCUMENT_PREFIX", DEFAULT_DOCUMENT_PREFIX)
    entradas = [f"{prefijo}{texto}" for texto in textos]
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

    `token` se mantiene por compatibilidad: los embeddings son locales.
    """
    prefijo = _prefijo("EMBEDDINGS_QUERY_PREFIX", DEFAULT_QUERY_PREFIX)
    try:
        return obtener_embeddings().embed_query(f"{prefijo}{texto}")
    except Exception as exc:  # noqa: BLE001 - se traduce a un error de dominio
        raise _error_conexion(exc) from exc


def validar_dimension(vector: list[float]) -> int:
    """Devuelve la dimensión real y la compara con EMBEDDINGS_DIM si existe."""
    dimension = len(vector)
    if dimension == 0:
        raise EmbeddingsError("Ollama devolvió un vector vacío.")

    esperada = os.getenv("EMBEDDINGS_DIM")
    if esperada is None or not esperada.strip():
        return dimension

    try:
        esperada_int = int(esperada)
    except ValueError as exc:
        raise EmbeddingsError("EMBEDDINGS_DIM debe ser un número entero.") from exc

    if esperada_int != dimension:
        raise EmbeddingsError(
            f"EMBEDDINGS_DIM={esperada_int} no coincide con la dimensión real "
            f"{dimension} del modelo '{obtener_modelo_embeddings()}'. "
            "Corrige la variable o cambia de modelo y reindexa."
        )

    return dimension


def sufijo_coleccion(dimension: int) -> str:
    """Sufijo común de las colecciones del modelo y dimensión actuales."""
    modelo = obtener_modelo_embeddings().lower()
    modelo_slug = "".join(
        caracter if caracter.isalnum() else "_" for caracter in modelo
    ).strip("_")
    return f"__{modelo_slug}_{dimension}"


def nombre_coleccion(area: str, dimension: int) -> str:
    """Nombre estable por área, modelo y dimensión para no mezclar vectores."""
    return f"{area}{sufijo_coleccion(dimension)}"
