"""Plantillas de prompt y formateo de contexto del pipeline RAG.

Se separan de la generación (``app.rag.llm.llm_client``) para poder cambiar
instrucciones o formato del contexto sin tocar la lógica de citas ni el cliente
del LLM.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover - solo para tipado
    from app.rag.retrieval.retriever import ChunkRecuperado

FALLBACK = "No encontré esa información en los documentos disponibles."


def formatear_contexto(chunks: list["ChunkRecuperado"]) -> str:
    """Numera los fragmentos para que el modelo pueda citarlos con [n]."""
    bloques: list[str] = []
    for indice, chunk in enumerate(chunks, start=1):
        bloques.append(
            f"[{indice}] Fuente: {chunk.fuente} | Área: {chunk.area_id} | "
            f"Fragmento: {chunk.chunk_index + 1}\n{chunk.texto.strip()}"
        )
    return "\n\n".join(bloques)


def construir_prompt(pregunta: str, chunks: list["ChunkRecuperado"]) -> str:
    """Prompt estricto: responder solo con el contexto y citar cada dato."""
    contexto = formatear_contexto(chunks)
    return (
        "Eres knowIA, un asistente que responde en español.\n"
        "Responde únicamente con la información del CONTEXTO.\n"
        "No inventes datos ni uses conocimiento externo.\n"
        f"Si el contexto no contiene la respuesta, responde exactamente: {FALLBACK}\n"
        "Cita cada afirmación con [1], [2], etc. según la fuente usada.\n\n"
        f"CONTEXTO:\n{contexto}\n\n"
        f"PREGUNTA: {pregunta}\n"
        "RESPUESTA:"
    )
