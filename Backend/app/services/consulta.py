import asyncio
import os
from collections.abc import AsyncIterator
from functools import lru_cache
from time import perf_counter
from uuid import uuid4
from weakref import WeakKeyDictionary, WeakValueDictionary
from langchain_core.messages import HumanMessage
from app.agents.orquestador.graph import construir_grafo
from app.agents.orquestador.state import OrquestadorEstado
from app.core.config_local import obtener_llm, obtener_llm_disenador
from app.rag.llm.llm_client import (
    FALLBACK,
    GenerationError,
    RespuestaRAG,
    construir_respuesta,
    es_fallback,
    quitar_referencias,
)
from app.services.metricas_consulta import RegistroConsulta, activar_registro


_bloqueos = WeakKeyDictionary()


def _timeout_nodo() -> float:
    try:
        return max(float(os.getenv("RAG_NODE_TIMEOUT", "120")), 1.0)
    except ValueError:
        return 120.0


ESTADOS_NODOS = {
    "clasificador": "Clasificación completada.",
    "condensar": "Consulta de búsqueda preparada.",
    "consultor": "Búsqueda documental completada.",
    "escritor": "Respuesta textual preparada.",
    "disenador": "Diagrama preparado.",
}


@lru_cache(maxsize=8)
def obtener_grafo(token: str | None = None):
    return construir_grafo(
        obtener_llm(token),
        llm_disenador=obtener_llm_disenador(token),
        token=token,
    )


def _estado_inicial(pregunta: str, area: str | None) -> OrquestadorEstado:
    return {
        "messages": [HumanMessage(content=pregunta)],
        "area": area,
    }


def _construir_salida(resultado: OrquestadorEstado) -> RespuestaRAG:
    texto = resultado.get("resultado_escritor") or FALLBACK
    if es_fallback(texto):
        texto = FALLBACK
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
    respuesta.respuesta = quitar_referencias(respuesta.respuesta)
    print("[RESPUESTA] Consulta finalizada: retornando respuesta", flush=True)
    return respuesta


def consultar(
    pregunta: str,
    area: str | None = None,
    session_id: str | None = None,
    token: str | None = None,
) -> RespuestaRAG:
    thread_id = session_id or str(uuid4())
    registro = RegistroConsulta(thread_id, "sync")
    try:
        with activar_registro(registro):
            resultado = obtener_grafo(token).invoke(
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
    pregunta: str,
    area: str | None = None,
    session_id: str | None = None,
    token: str | None = None,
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
            grafo = await asyncio.to_thread(obtener_grafo, token)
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
                            actualizacion = await asyncio.wait_for(
                                anext(stream), timeout=_timeout_nodo()
                            )
                        except StopAsyncIteration:
                            break
                        except asyncio.TimeoutError as exc:
                            raise GenerationError(
                                "La generación tardó demasiado. Intenta de nuevo "
                                "o simplifica la consulta."
                            ) from exc
                    for nodo, cambios in actualizacion.items():
                        if nodo not in ESTADOS_NODOS or not isinstance(cambios, dict):
                            continue
                        resultado.update(cambios)
                        if nodo == "disenador" and not cambios.get("resultado_diseñador"):
                            continue
                        yield {"type": "status", "message": ESTADOS_NODOS[nodo]}
            finally:
                await stream.aclose()
            respuesta = _construir_salida(resultado)
            registro.finalizar()
            yield respuesta
    except BaseException as exc:
        registro.finalizar(exc)
        raise
