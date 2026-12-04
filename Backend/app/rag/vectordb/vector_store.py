import uuid

from app.core.settings import get_settings
from app.rag.embeddings.embedder import obtener_modelo_embeddings
from app.rag.vectordb.qdrant_rest import QdrantRestClient

_settings = get_settings()
client = QdrantRestClient(
    url=_settings.qdrant_url,
    api_key=_settings.qdrant_api_key,
    timeout=_settings.qdrant_timeout,
)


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


def _filtro_documento(
    documento_id: str,
    desde_indice: int | None = None,
) -> dict:
    """Filtro REST equivalente a FieldCondition sobre ``documento_id``."""
    condiciones = [{"key": "documento_id", "match": {"value": documento_id}}]
    if desde_indice is not None:
        condiciones.append(
            {"key": "chunk_index", "range": {"gte": desde_indice}}
        )
    return {"must": condiciones}


def crear_coleccion(nombre: str, dimension: int) -> None:
    """Crea la colección con la dimensión real del modelo de embeddings."""
    if dimension <= 0:
        raise ValueError("La dimensión de la colección debe ser mayor que cero.")

    if client.collection_exists(nombre):
        info = client.get_collection(nombre)
        vectores = info.config.params.vectors
        if isinstance(vectores, dict):
            existente = next(iter(vectores.values())).size
        else:
            existente = vectores.size
        if existente != dimension:
            raise RuntimeError(
                f"La colección '{nombre}' tiene dimensión {existente}, pero el "
                f"modelo actual genera {dimension}. Elimina la colección o "
                "reindexa con otro nombre."
            )
        return

    client.create_collection(nombre, dimension)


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
            {
                "id": ids[indice] if ids is not None else str(uuid.uuid4()),
                "vector": vectores[indice],
                "payload": payloads[indice],
            }
            for indice in range(inicio, fin)
        ]
        client.upsert(nombre_coleccion, puntos)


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
        nombre_coleccion,
        filtro=_filtro_documento(documento_id),
        limite=max(limite, 64),
        with_payload=True,
        with_vector=False,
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
        nombre_coleccion,
        vector_consulta,
        limite=limite,
        score_threshold=score_threshold,
    )
    return resultado.points


def eliminar_chunks_sobrantes(
    nombre_coleccion: str,
    documento_id: str,
    desde_indice: int,
) -> None:
    """Elimina chunks viejos si el documento reindexado quedó más corto."""
    if not client.collection_exists(nombre_coleccion):
        return

    client.delete(
        nombre_coleccion,
        _filtro_documento(documento_id, desde_indice),
    )


def eliminar_coleccion(nombre: str) -> None:
    if client.collection_exists(nombre):
        client.delete_collection(nombre)
