"""Pipeline RAG: recuperar contexto y generar una respuesta."""

from app.rag.generation import RespuestaRAG, generar_respuesta
from app.rag.retrieval import recuperar_chunks


def responder(pregunta: str, area: str | None = None) -> RespuestaRAG:
    chunks = recuperar_chunks(pregunta, area=area)
    return generar_respuesta(pregunta, chunks)
