import uuid  # Agregado: Necesario para generar los IDs únicos
import random
from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance, PointStruct

# Inicializar el cliente
client = QdrantClient("http://localhost:6333")

def crear_coleccion(nombre: str):
    if client.collection_exists(collection_name=nombre):
        # Si la colección ya existe, no hacemos nada
        return
    client.create_collection(
        collection_name=nombre,
        vectors_config=VectorParams(
            size=4,
            distance=Distance.DOT
        )
    )

def agregar_vector(nombre_coleccion: str, vector: list, payload: any):
    # Corregido: Se cambió 'area_limpia' por 'nombre_coleccion' para que tenga sentido
    if isinstance(payload, str):
        payload_dict = {"page_content": payload}
    elif hasattr(payload, "page_content"):
        payload_dict = {
            "page_content": payload.page_content,
            "metadata": getattr(payload, "metadata", {})
        }
    else:
        payload_dict = dict(payload)
        
    punto = PointStruct(
        id=str(uuid.uuid4()), 
        vector=vector,
        payload=payload_dict
    )
    
    # Agregado: Operación para insertar el punto en la colección
    client.upsert(
        collection_name=nombre_coleccion,
        points=[punto]
    )

def buscar_vectores(nombre_coleccion: str, vector_consulta: list, limite=2):
    """
    Realiza una búsqueda de similitud en Qdrant.
    """
    # Corregido: Se dinamizó el nombre de la colección en lugar de dejar "test_collection" fijo
    resultado = client.query_points(
        collection_name=nombre_coleccion,
        query=vector_consulta,
        limit=limite
    )
    return resultado.points

def generarUnVectorDePrueba():
    return [random.random() for _ in range(4)]
