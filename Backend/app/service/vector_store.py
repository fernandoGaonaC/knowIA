import os
import uuid
from pathlib import Path

from dotenv import load_dotenv
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PointStruct,
    Range,
    VectorParams,
)

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
client = QdrantClient(
    QDRANT_URL,
    timeout=float(os.getenv("QDRANT_TIMEOUT", "10")),
)


def crear_coleccion(nombre: str, dimension: int) -> None:
    """Crea la colección con la dimensión real del modelo de embeddings."""
    if dimension <= 0:
        raise ValueError("La dimensión de la colección debe ser mayor que cero.")

    if client.collection_exists(collection_name=nombre):
        info = client.get_collection(collection_name=nombre)
        existente = info.config.params.vectors.size
        if existente != dimension:
            raise RuntimeError(
                f"La colección '{nombre}' tiene dimensión {existente}, pero el "
                f"modelo actual genera {dimension}. Elimina la colección o "
                "reindexa con otro nombre."
            )
        return

    client.create_collection(
        collection_name=nombre,
        vectors_config=VectorParams(size=dimension, distance=Distance.COSINE),
    )


def agregar_vectores(
    nombre_coleccion: str,
    vectores: list[list[float]],
    payloads: list[dict],
    ids: list[str] | None = None,
    batch_size: int = 64,
) -> None:
    """Inserta vectores por lotes. Los IDs permiten reindexar sin duplicar."""
    if len(vectores) != len(payloads):
        raise ValueError("La cantidad de vectores y payloads debe coincidir.")
    if ids is not None and len(ids) != len(vectores):
        raise ValueError("La cantidad de IDs y vectores debe coincidir.")

    for inicio in range(0, len(vectores), batch_size):
        fin = min(inicio + batch_size, len(vectores))
        puntos = [
            PointStruct(
                id=ids[indice] if ids is not None else str(uuid.uuid4()),
                vector=vectores[indice],
                payload=payloads[indice],
            )
            for indice in range(inicio, fin)
        ]
        client.upsert(collection_name=nombre_coleccion, points=puntos)


def agregar_vector(nombre_coleccion: str, vector: list[float], payload: dict) -> None:
    """Compatibilidad para insertar un único vector."""
    agregar_vectores(nombre_coleccion, [vector], [payload])


def listar_chunks_documento(
    nombre_coleccion: str,
    documento_id: str,
    limite: int = 32,
):
    """Devuelve los chunks de un documento ordenados por su índice."""
    puntos, _ = client.scroll(
        collection_name=nombre_coleccion,
        scroll_filter=Filter(
            must=[
                FieldCondition(
                    key="documento_id",
                    match=MatchValue(value=documento_id),
                ),
            ]
        ),
        limit=max(limite, 64),
        with_payload=True,
        with_vectors=False,
    )
    puntos.sort(key=lambda punto: int((punto.payload or {}).get("chunk_index", 0)))
    return puntos[:limite]


def buscar_vectores(
    nombre_coleccion: str,
    vector_consulta: list[float],
    limite: int = 5,
    score_threshold: float | None = None,
):
    """Búsqueda por similitud dentro de una colección."""
    resultado = client.query_points(
        collection_name=nombre_coleccion,
        query=vector_consulta,
        limit=limite,
        score_threshold=score_threshold,
    )
    return resultado.points


def eliminar_chunks_sobrantes(
    nombre_coleccion: str,
    documento_id: str,
    desde_indice: int,
) -> None:
    """Elimina chunks viejos si el documento reindexado quedó más corto."""
    if not client.collection_exists(collection_name=nombre_coleccion):
        return

    client.delete(
        collection_name=nombre_coleccion,
        points_selector=Filter(
            must=[
                FieldCondition(
                    key="documento_id",
                    match=MatchValue(value=documento_id),
                ),
                FieldCondition(
                    key="chunk_index",
                    range=Range(gte=desde_indice),
                ),
            ]
        ),
    )


def eliminar_coleccion(nombre: str) -> None:
    if client.collection_exists(collection_name=nombre):
        client.delete_collection(collection_name=nombre)
