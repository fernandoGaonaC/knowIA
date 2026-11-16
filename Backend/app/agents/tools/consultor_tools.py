from langchain_core.tools import tool
from app.rag.embeddings import EmbeddingsError
from app.rag.retrieval import RetrievalError, recuperar_chunks

@tool
def buscar_documentos_rag(pregunta: str, area: str | None = None) -> str:
    """Busca y recupera fragmentos de documentos relevantes de la base de conocimiento.
    
    Usa esta herramienta siempre que necesites consultar información oficial, 
    procesos o datos técnicos antes de responder.
    
    Args:
        pregunta: La consulta o términos clave a buscar.
        area: El departamento o área específica (opcional).
    """
    print("[HERRAMIENTA] buscar_documentos_rag: iniciando búsqueda")
    try:
        chunks = recuperar_chunks(pregunta, area=area)
    except (EmbeddingsError, RetrievalError) as exc:
        print("[HERRAMIENTA] buscar_documentos_rag: error en la búsqueda")
        return f"Error al consultar la base de conocimiento: {exc}"

    if not chunks:
        print("[HERRAMIENTA] buscar_documentos_rag: sin resultados")
        return "No se encontró información relevante en los documentos."

    print(
        "[HERRAMIENTA] buscar_documentos_rag: "
        f"{len(chunks)} fragmentos encontrados"
    )
    # Convertimos los chunks a texto plano legible para el agente
    resultados = []
    for c in chunks:
        resultados.append(
            f"Fuente: {c.fuente} (Área: {c.area_id}, Score: {round(c.score, 4)})\n"
            f"Contenido: {c.texto}"
        )
    return "\n\n---\n\n".join(resultados)
