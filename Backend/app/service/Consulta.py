import asyncio
from collections.abc import AsyncIterator
from functools import lru_cache
from time import perf_counter
from uuid import uuid4
from weakref import WeakKeyDictionary, WeakValueDictionary

from langchain_core.messages import HumanMessage

from app.agents.orquestador.graph import construir_grafo
from app.agents.orquestador.state import OrquestadorEstado
from app.core.config_local import obtener_llm
from app.rag.generation import FALLBACK, RespuestaRAG, construir_respuesta
from app.service.metricas_consulta import RegistroConsulta, activar_registro

_bloqueos = WeakKeyDictionary()
ESTADOS_NODOS = {
    "clasificador": "Clasificación completada.",
    "consultor": "Búsqueda documental completada.",
    "arquitecto": "Estructura de la respuesta preparada.",
    "escritor": "Respuesta textual preparada.",
    "disenador": "Diagrama preparado.",
}


@lru_cache(maxsize=1)
def obtener_grafo():
    return construir_grafo(obtener_llm())


def _estado_inicial(pregunta: str, area: str | None) -> OrquestadorEstado:
    return {
        "messages": [HumanMessage(content=pregunta)],
        "area": area,
    }


def _construir_salida(resultado: OrquestadorEstado) -> RespuestaRAG:
    texto = resultado.get("resultado_escritor") or FALLBACK
    diagrama = resultado.get("resultado_diseñador", "")
    contenido = (
        "\n\n".join(parte for parte in (texto, diagrama) if parte)
        if texto != FALLBACK else FALLBACK
    )
    chunks = resultado.get("chunks", [])
    if not resultado.get("necesita_rag", True) and not chunks:
        respuesta = RespuestaRAG(respuesta=contenido, fuentes=[])
    else:
        respuesta = construir_respuesta(contenido, chunks)
    print("[RESPUESTA] Consulta finalizada: retornando respuesta", flush=True)
    return respuesta


def consultar(
    pregunta: str, area: str | None = None, session_id: str | None = None
) -> RespuestaRAG:
    thread_id = session_id or str(uuid4())
    registro = RegistroConsulta(thread_id, "sync")
    try:
        with activar_registro(registro):
            resultado = obtener_grafo().invoke(
                _estado_inicial(pregunta, area),
                config={"configurable": {"thread_id": thread_id}},
            )
        respuesta = _construir_salida(resultado)
    except BaseException as exc:
        registro.finalizar(exc)
        raise
    registro.finalizar()
    return respuesta


async def consultar_stream(
    pregunta: str, area: str | None = None, session_id: str | None = None
) -> AsyncIterator[dict | RespuestaRAG]:
    loop = asyncio.get_running_loop()
    bloqueos = _bloqueos.setdefault(loop, WeakValueDictionary())
    thread_id = session_id or str(uuid4())
    bloqueo = bloqueos.get(thread_id)
    if bloqueo is None:
        bloqueo = asyncio.Lock()
        bloqueos[thread_id] = bloqueo

    registro = RegistroConsulta(thread_id, "stream")
    espera = perf_counter()
    try:
        async with bloqueo:
            registro.datos["espera_sesion_ms"] = round(
                (perf_counter() - espera) * 1000, 3
            )
            grafo = await asyncio.to_thread(obtener_grafo)
            resultado: OrquestadorEstado = {}
            stream = grafo.astream(
                _estado_inicial(pregunta, area),
                config={"configurable": {"thread_id": thread_id}},
                stream_mode="updates",
            )
            try:
                while True:
                    # No se mantiene el ContextVar activo mientras se entrega un evento.
                    with activar_registro(registro):
                        try:
                            actualizacion = await anext(stream)
                        except StopAsyncIteration:
                            break
                    for nodo, cambios in actualizacion.items():
                        if nodo not in ESTADOS_NODOS or not isinstance(cambios, dict):
                            continue
                        resultado.update(cambios)
                        yield {"type": "status", "message": ESTADOS_NODOS[nodo]}
            finally:
                await stream.aclose()
            respuesta = _construir_salida(resultado)
            registro.finalizar()
            yield respuesta
    except BaseException as exc:
        registro.finalizar(exc)
        raise
