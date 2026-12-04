from langchain_core.tools import tool
from app.rag.embeddings.embedder import EmbeddingsError
from app.rag.retrieval.retriever import RetrievalError, recuperar_chunks

@tool
def buscar_documentos_rag(pregunta: str, area: str | None = None) -> str:
   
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
