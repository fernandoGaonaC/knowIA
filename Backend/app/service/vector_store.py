from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance, PointStruct

client = QdrantClient("http://localhost:6333")

if client.collection_exists(collection_name="my_collection"):
    client.delete_collection(collection_name="my_collection")

client.create_collection(
    collection_name="my_collection",
    vectors_config=VectorParams(
        size=4,  
        distance=Distance.DOT
    )
)

operation_info = client.upsert(
    collection_name="my_collection",
    wait=True,
    points=[
        PointStruct(id=1, vector=[0.05, 0.61, 0.76, 0.74], payload={"city": "Berlin"}),
        PointStruct(id=2, vector=[0.06, 0.71, 0.86, 0.84], payload={"city": "Bogota"})
    ]
)

print("Datos insertados correctamente:", operation_info)


def buscar_vectores(vector_consulta, limite=2):
    """
    Realiza una búsqueda de similitud en Qdrant.
    """
    resultado = client.query_points(
        collection_name="my_collection",
        query=vector_consulta,
        limit=limite  
    )
    return resultado.points

vector_de_prueba = [0.05, 0.60, 0.75, 0.73] 
resultados = buscar_vectores(vector_de_prueba)

print("\n--- Resultados de la consulta ---")
for res in resultados:
    print(f"ID: {res.id} | Puntaje (Score): {res.score:.4f} | Payload: {res.payload}")