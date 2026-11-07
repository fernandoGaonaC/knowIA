from langchain.tools import tool

@tool
def buscar_en_qdrant(consulta_texto: str) -> str:
    """Busca información en la base de datos vectorial de Qdrant según la consulta del usuario."""
    vector_simulado = [0.05, 0.60, 0.75, 0.73] 
    
    resultados = client.query_points(
        collection_name="my_collection",
        query=vector_simulado,
        limit=2
    )
    
    # Formateamos los resultados para que el LLM los entienda fácilmente
    info_encontrada = []
    for res in resultados.points:
        info_encontrada.append(f"ID: {res.id}, Datos: {res.payload}, Score: {res.score}")
    
    return "\n".join(info_encontrada)


@tool 
def obtener_ciudades() -> str:
    """Devuelve una lista de ciudades registradas en la base de datos vectorial de Qdrant."""
    vector_simulado = [0.05, 0.60, 0.75, 0.73] 
    
    resultados = client.query_points(
        collection_name="my_collection",
        query=vector_simulado,
        limit=10
    )
    
    ciudades = []
    for res in resultados.points:
        if "city" in res.payload:
            ciudades.append(res.payload["city"])
    
    return "\n".join(ciudades)

retriever_tool =[buscar_en_qdrant, obtener_ciudades]