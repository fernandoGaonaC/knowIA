import os
from functools import lru_cache
from pathlib import Path
from dotenv import load_dotenv
from langchain_openai import OpenAIEmbeddings

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

# Los embeddings pertenecen al proveedor central de modelos configurado por
# el backend. No requieren un modelo local como Ollama.
DEFAULT_MODEL = "openai/text-embedding-3-small"
DEFAULT_BASE_URL = "https://models.github.ai/inference"

# Los modelos de OpenAI/GitHub no usan prefijos tipo nomic-embed-text
DEFAULT_DOCUMENT_PREFIX = ""
DEFAULT_QUERY_PREFIX = ""


class EmbeddingsError(RuntimeError):
    """Error controlado al generar embeddings."""


class SesionExpiradaError(EmbeddingsError):
    """El token OAuth de GitHub caducó o fue revocado (HTTP 401)."""


@lru_cache(maxsize=1)
def obtener_modelo_embeddings() -> str:
    return (
        os.getenv("GITHUB_EMBEDDINGS_MODEL", DEFAULT_MODEL).strip()
        or DEFAULT_MODEL
    )


@lru_cache(maxsize=64)
def obtener_embeddings(token: str) -> OpenAIEmbeddings:
    if not token or not token.strip():
        raise SesionExpiradaError("No hay un token de sesión de GitHub activo.")

    base_url = os.getenv("GITHUB_MODELS_BASE_URL", DEFAULT_BASE_URL).rstrip("/")
    return OpenAIEmbeddings(
        model=obtener_modelo_embeddings(),
        api_key=token,
        base_url=base_url,
    )


def _prefijo(variable: str, default: str) -> str:
    valor = os.getenv(variable)
    return default if valor is None else valor


def _error_conexion(exc: Exception) -> EmbeddingsError:
    texto_error = str(exc)
    if "401" in texto_error or "Unauthorized" in texto_error or "Bad credentials" in texto_error:
        return SesionExpiradaError(
            "El token de sesión de GitHub caducó o no tiene permiso 'Models: Read'."
        )

    base_url = os.getenv("GITHUB_MODELS_BASE_URL", DEFAULT_BASE_URL)
    modelo = obtener_modelo_embeddings()
    return EmbeddingsError(
        f"No se pudieron generar embeddings con GitHub Models (modelo '{modelo}' en "
        f"'{base_url}'). Verifica la conexión y los límites de tasa. Detalle: {exc}"
    )


def embeber_chunks(
    textos: list[str],
    token: str,
    batch_size: int = 32,
) -> list[list[float]]:
    """Genera un vector por chunk, en lotes, usando el token de sesión del usuario."""
    if not textos:
        return []

    prefijo = _prefijo("EMBEDDINGS_DOCUMENT_PREFIX", DEFAULT_DOCUMENT_PREFIX)
    entradas = [f"{prefijo}{texto}" for texto in textos]
    embeddings = obtener_embeddings(token)
    vectores: list[list[float]] = []

    try:
        for inicio in range(0, len(entradas), batch_size):
            lote = entradas[inicio : inicio + batch_size]
            vectores.extend(embeddings.embed_documents(lote))
    except Exception as exc:  # noqa: BLE001 - se traduce a un error de dominio
        raise _error_conexion(exc) from exc

    if len(vectores) != len(textos):
        raise EmbeddingsError(
            f"GitHub Models devolvió {len(vectores)} vectores para {len(textos)} chunks."
        )

    return vectores


def embeber_consulta(texto: str, token: str) -> list[float]:
    """Genera el vector de una pregunta usando el token de sesión del usuario."""
    prefijo = _prefijo("EMBEDDINGS_QUERY_PREFIX", DEFAULT_QUERY_PREFIX)
    try:
        return obtener_embeddings(token).embed_query(f"{prefijo}{texto}")
    except Exception as exc:  # noqa: BLE001 - se traduce a un error de dominio
        raise _error_conexion(exc) from exc


def validar_dimension(vector: list[float]) -> int:
    """Devuelve la dimensión real y la compara con EMBEDDINGS_DIM si existe."""
    dimension = len(vector)
    if dimension == 0:
        raise EmbeddingsError("GitHub Models devolvió un vector vacío.")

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
