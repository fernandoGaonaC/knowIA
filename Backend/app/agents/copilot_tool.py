"""Herramienta RAG para el agente de GitHub Copilot.

La búsqueda vectorial y los embeddings siguen viviendo en ``app.rag``; este
módulo solo expone ``recuperar_chunks`` al modelo como una herramienta
personalizada del SDK de Copilot.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable

from copilot import Tool, define_tool
from pydantic import BaseModel, Field

from app.rag.embeddings.embedder import EmbeddingsError
from app.rag.retrieval.retriever import (
    ChunkRecuperado,
    RetrievalError,
    recuperar_chunks,
)

NOMBRE_HERRAMIENTA_RAG = "buscar_documentos_rag"


class BusquedaRAGParams(BaseModel):
    """Argumentos que el modelo puede enviar a la herramienta RAG."""

    consulta: str = Field(
        min_length=1,
        max_length=4000,
        description=(
            "Consulta autónoma en español con los términos concretos que se "
            "quieren buscar en los documentos indexados."
        ),
    )
    area: str | None = Field(
        default=None,
        description=(
            "Área documental opcional (por ejemplo 'proceso', 'finanzas' o "
            "'documentacion'). Si se omite, se busca en todas las áreas."
        ),
    )


def _clave(chunk: ChunkRecuperado) -> tuple[str, str, int]:
    return chunk.coleccion, chunk.documento_id, chunk.chunk_index


def _formatear_chunks(
    chunks: list[ChunkRecuperado],
    *,
    inicio: int = 0,
) -> str:
    """Formatea fragmentos con índices estables para que el modelo los cite."""
    bloques: list[str] = []
    for desplazamiento, chunk in enumerate(chunks, start=1):
        indice = inicio + desplazamiento
        bloques.append(
            f"[{indice}] Fuente: {chunk.fuente} | Área: {chunk.area_id} | "
            f"Fragmento: {chunk.chunk_index + 1}\n{chunk.texto.strip()}"
        )
    return "\n\n".join(bloques)


def crear_herramienta_rag(
    token: str,
    area: str | None = None,
    *,
    al_recuperar: Callable[[list[ChunkRecuperado]], None] | None = None,
    al_fallar: Callable[[Exception], None] | None = None,
) -> Tool:
    """Crea la herramienta ``buscar_documentos_rag`` ligada a un usuario.

    El token y el área se capturan en el cierre para que el modelo nunca tenga
    que ver (ni pueda elegir) las credenciales de GitHub del usuario.
    """
    if not token or not token.strip():
        raise ValueError("Se requiere un token de GitHub para crear la herramienta RAG.")

    vistos: set[tuple[str, str, int]] = set()

    @define_tool(
        description=(
            "Busca en la base documental vectorial de knowIA y devuelve los "
            "fragmentos más relevantes con su número de cita. Úsala SIEMPRE "
            "antes de responder preguntas sobre documentos, procesos, actas, "
            "políticas o cualquier dato interno."
        ),
        params_type=BusquedaRAGParams,
        skip_permission=True,
    )
    async def buscar_documentos_rag(params: BusquedaRAGParams) -> str:
        consulta = params.consulta.strip()
        if not consulta:
            return "La consulta de búsqueda está vacía."

        area_busqueda = (params.area or area or None)
        try:
            chunks = await asyncio.to_thread(
                recuperar_chunks,
                consulta,
                area=area_busqueda,
                token=token,
            )
        except (EmbeddingsError, RetrievalError) as exc:
            if al_fallar is not None:
                al_fallar(exc)
            return f"Error al consultar la base de conocimiento: {exc}"

        nuevos = [chunk for chunk in chunks if _clave(chunk) not in vistos]
        inicio = len(vistos)
        for chunk in nuevos:
            vistos.add(_clave(chunk))

        if al_recuperar is not None:
            al_recuperar(nuevos)

        if not nuevos:
            return (
                "No se encontró información relevante en los documentos "
                "disponibles para esa consulta."
            )

        return _formatear_chunks(nuevos, inicio=inicio)

    return buscar_documentos_rag
