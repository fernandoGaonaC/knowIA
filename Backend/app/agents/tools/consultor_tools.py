from typing import Annotated
from langchain_core.tools import tool
from loguru import logger
from app.rag.embeddings.embedder import EmbeddingsError
from app.rag.retrieval.retriever import RetrievalError, recuperar_chunks

log_tool = logger.bind(agente="herramienta")

@tool
def buscar_documentos_rag(
    pregunta: Annotated[str, "Consulta o palabras clave específicas a buscar en la base documental."],
    area: Annotated[str | None, "Área temática opcional para filtrar la búsqueda (ej. 'legal', 'ti', 'rrhh')."] = None,
) -> str:
    """Busca fragmentos relevantes en la base de conocimiento interna (Qdrant).
    Úsala siempre que necesites datos factuales, políticas, procesos o documentación interna antes de responder.
    """
    log_tool.info("buscar_documentos_rag: iniciando búsqueda | area={}", area or "todas")
    try:
        chunks = recuperar_chunks(pregunta, area=area)
    except (EmbeddingsError, RetrievalError) as exc:
        log_tool.error("buscar_documentos_rag: error en la búsqueda -> {}", exc)
        return f"Error al consultar la base de conocimiento: {exc}"

    if not chunks:
        log_tool.warning("buscar_documentos_rag: sin resultados")
        return "No se encontró información relevante en los documentos."

    log_tool.info("buscar_documentos_rag: {} fragmentos encontrados", len(chunks))

    # Numera cada fragmento, [2]... para que el escritor pueda citarlos correctamente
    resultados = []
    for indice, c in enumerate(chunks, start=1):
        resultados.append(
            f"[{indice}] Fuente: {c.fuente} (Área: {c.area_id}, Score: {round(c.score, 4)})\n"
            f"Contenido: {c.texto}"
        )
    return "\n\n---\n\n".join(resultados)
