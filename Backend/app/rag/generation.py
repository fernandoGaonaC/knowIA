import re
from dataclasses import dataclass, field
from app.core.config_local import obtener_llm

from app.rag.retrieval import ChunkRecuperado



FALLBACK = "No encontré esa información en los documentos disponibles."


class GenerationError(RuntimeError):
    """Error controlado al generar la respuesta."""


@dataclass
class Fuente:
    indice: int
    fuente: str
    area: str
    chunk_index: int
    score: float


@dataclass
class RespuestaRAG:
    respuesta: str
    fuentes: list[Fuente] = field(default_factory=list)


def _formatear_contexto(chunks: list[ChunkRecuperado]) -> str:
    bloques = []
    for indice, chunk in enumerate(chunks, start=1):
        bloques.append(
            f"[{indice}] Fuente: {chunk.fuente} | Área: {chunk.area_id} | "
            f"Fragmento: {chunk.chunk_index + 1}\n{chunk.texto.strip()}"
        )
    return "\n\n".join(bloques)


def _construir_prompt(pregunta: str, chunks: list[ChunkRecuperado]) -> str:
    contexto = _formatear_contexto(chunks)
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



def generar_respuesta(
    pregunta: str,
    chunks: list[ChunkRecuperado],
) -> RespuestaRAG:
    """Genera una respuesta fundamentada y devuelve solo las fuentes citadas."""
    if not chunks:
        return RespuestaRAG(respuesta=FALLBACK, fuentes=[])

    try:
        respuesta_llm = obtener_llm().invoke(_construir_prompt(pregunta, chunks))
        contenido = getattr(respuesta_llm, "content", respuesta_llm)
    except Exception as exc:  # noqa: BLE001 - dependencia externa
        raise GenerationError(
            f"No se pudo generar la respuesta con Ollama: {exc}"
        ) from exc

    return construir_respuesta(str(contenido), chunks)


def construir_respuesta(contenido: str, chunks: list[ChunkRecuperado]) -> RespuestaRAG:
    """Asocia a la respuesta final las fuentes recuperadas que cita."""
    contenido = contenido.strip() or FALLBACK
    if not chunks or contenido == FALLBACK:
        return RespuestaRAG(respuesta=FALLBACK, fuentes=[])

    fuentes = [
        Fuente(
            indice=indice,
            fuente=chunk.fuente,
            area=chunk.area_id,
            chunk_index=chunk.chunk_index,
            score=chunk.score,
        )
        for indice, chunk in enumerate(chunks, start=1)
    ]

    citados = {
        int(indice)
        for indice in re.findall(r"\[(\d+)\]", contenido)
        if 1 <= int(indice) <= len(fuentes)
    }
    if citados:
        fuentes = [fuente for fuente in fuentes if fuente.indice in citados]
    else:
        contenido = (
            contenido.rstrip()
            + "\n\nFuentes: "
            + ", ".join(f"[{fuente.indice}] {fuente.fuente}" for fuente in fuentes)
        )

    return RespuestaRAG(respuesta=contenido, fuentes=fuentes)
