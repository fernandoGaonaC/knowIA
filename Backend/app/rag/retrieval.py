
import os
from dataclasses import dataclass
from functools import lru_cache

from app.rag.embeddings import (
    embeber_consulta,
    nombre_coleccion,
    sufijo_coleccion,
)
from app.rag.nombres import normalizar_area
from app.service.vector_store import buscar_vectores, client


class RetrievalError(RuntimeError):
    """Error controlado durante la recuperación."""


@dataclass
class ChunkRecuperado:
    texto: str
    fuente: str
    area_id: str
    documento_id: str
    chunk_index: int
    score: float
    coleccion: str


def _entero_env(nombre: str, default: int) -> int:
    valor = os.getenv(nombre)
    if valor is None or not valor.strip():
        return default
    try:
        return int(valor)
    except ValueError:
        return default


def _float_env(nombre: str, default: float) -> float:
    valor = os.getenv(nombre)
    if valor is None or not valor.strip():
        return default
    try:
        return float(valor)
    except ValueError:
        return default


def _dimension_coleccion(nombre: str) -> int | None:
    info = client.get_collection(nombre)
    vectores = info.config.params.vectors
    if hasattr(vectores, "size"):
        return int(vectores.size)
    if isinstance(vectores, dict):
        primero = next(iter(vectores.values()), None)
        if primero is not None and hasattr(primero, "size"):
            return int(primero.size)
    return None


@lru_cache(maxsize=4)
def _colecciones_compatibles(dimension: int) -> list[str]:
    """Colecciones del modelo/dimensión actuales, opcionalmente por área."""
    sufijo = sufijo_coleccion(dimension)
    compatibles: list[str] = []
    for descripcion in client.get_collections().collections:
        if not descripcion.name.endswith(sufijo):
            continue
        try:
            if _dimension_coleccion(descripcion.name) == dimension:
                compatibles.append(descripcion.name)
        except Exception:  # noqa: BLE001 - una colección rota no debe tumbar la consulta
            continue
    return compatibles


def recuperar_chunks(
    pregunta: str,
    area: str | None = None,
    top_k: int | None = None,
    score_threshold: float | None = None,
) -> list[ChunkRecuperado]:
    """Busca los fragmentos más relevantes para una pregunta.

    Si se indica `area`, busca solo en la colección de esa área. Si no, busca
    en todas las colecciones compatibles con el modelo y dimensión actuales.
    """
    pregunta = pregunta.strip()
    if not pregunta:
        return []

    if top_k is None:
        top_k = _entero_env("RAG_TOP_K", 5)
    if score_threshold is None:
        score_threshold = _float_env("RAG_SCORE_THRESHOLD", 0.2)
    if top_k <= 0:
        return []

    vector = embeber_consulta(pregunta)
    dimension = len(vector)

    if area:
        try:
            area_normalizada = normalizar_area(area)
        except ValueError as exc:
            raise RetrievalError(str(exc)) from exc
        colecciones = [nombre_coleccion(area_normalizada, dimension)]
    else:
        try:
            colecciones = _colecciones_compatibles(dimension)
        except Exception as exc:  # noqa: BLE001 - dependencia externa
            raise RetrievalError(
                f"No se pudo consultar Qdrant: {exc}"
            ) from exc

    resultados: list[ChunkRecuperado] = []
    for coleccion in colecciones:
        try:
            if not client.collection_exists(coleccion):
                continue
            puntos = buscar_vectores(
                coleccion,
                vector,
                limite=top_k,
                score_threshold=score_threshold,
            )
        except Exception as exc:  # noqa: BLE001 - dependencia externa
            raise RetrievalError(
                f"No se pudo buscar en la colección '{coleccion}': {exc}"
            ) from exc
        for punto in puntos:
            payload = punto.payload or {}
            resultados.append(
                ChunkRecuperado(
                    texto=str(payload.get("texto", "")),
                    fuente=str(payload.get("fuente", "desconocido")),
                    area_id=str(payload.get("area_id", "")),
                    documento_id=str(payload.get("documento_id", "")),
                    chunk_index=int(payload.get("chunk_index", 0)),
                    score=float(punto.score),
                    coleccion=coleccion,
                )
            )

    resultados.sort(key=lambda resultado: resultado.score, reverse=True)
    return resultados[:top_k]
