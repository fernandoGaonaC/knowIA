import re

from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import StateGraph, START, END
from app.agents.escritor.agent import fabricar_agente as agente_escritor
from app.agents.Diseñador.agent import fabricar_agente_disenador as agente_disenador
from app.agents.Arquitecto.agent import fabricar_agente as agente_arquitecto
from app.agents.orquestador.router import (
    clasificador,
    decidir_ruta_post_arquitecto,
    decidir_ruta_post_consultor,
    decidir_ruta_post_clasificador,
    historial_reciente,
    requiere_diagrama,
)
from app.agents.orquestador.state import OrquestadorEstado
from app.rag.generation import FALLBACK, _construir_prompt
from app.rag.retrieval import recuperar_chunks
from app.service.metricas_consulta import medir_nodo


def construir_grafo(llm, checkpointer=None):
    escritor = agente_escritor(llm, [])
    disenador = agente_disenador(llm, [])
    arquitecto = agente_arquitecto(llm, [])

    clasificar_nodo = clasificador(llm)
    @medir_nodo("consultor")
    def consultor_nodo(estado: OrquestadorEstado):
        print("[AGENTE] Consultor ejecutándose", flush=True)
        pregunta = estado["messages"][-1].content
        chunks = recuperar_chunks(pregunta, area=estado.get("area"))
        if not chunks:
            return {
                "chunks": [],
                "resultado_consultor": FALLBACK,
                "messages": [AIMessage(content=FALLBACK)],
            }
        return {
            "chunks": chunks,
            "resultado_consultor": _construir_prompt(pregunta, chunks),
        }

    def entrada_agente(estado: OrquestadorEstado, contenido: str) -> str:
        return (
            f"Pregunta original: {estado['messages'][-1].content}\n"
            f"Directriz: {estado['directriz_estilo']}\n"
            "Trabaja únicamente con el contenido proporcionado, sin inventar datos. "
            "Conserva las referencias [n] a las fuentes.\n\n"
            f"Se anexará un diagrama: {requiere_diagrama(estado)}.\n\n"
            f"Historial reciente:\n{historial_reciente(estado)}\n\n"
            f"Contenido:\n{contenido}"
        )

    @medir_nodo("escritor")
    def escritor_nodo(estado: OrquestadorEstado):
        print("[AGENTE] Escritor ejecutándose", flush=True)
        entrada = (
            estado.get("resultado_arquitecto")
            or estado.get("resultado_consultor")
            or ""
        )
        resultado = escritor.invoke({
            "messages": [{"role": "user", "content": entrada_agente(estado, entrada)}]
        })
        texto = re.sub(
            r"```mermaid\b.*?```",
            "",
            resultado["messages"][-1].text,
            flags=re.DOTALL | re.IGNORECASE,
        ).strip() or FALLBACK
        return {
            "resultado_escritor": texto,
            "messages": [AIMessage(content=texto)],
        }

    @medir_nodo("disenador")
    def disenador_nodo(estado: OrquestadorEstado):
        print("[AGENTE] Diseñador ejecutándose", flush=True)
        entrada = (
            estado.get("resultado_arquitecto")
            or estado.get("resultado_consultor")
            or ""
        )
        resultado = disenador.invoke({
            "messages": [{"role": "user", "content": entrada_agente(estado, entrada)}]
        })
        diagrama = resultado["structured_response"]
        return {"resultado_diseñador": f"```mermaid\n{diagrama.codigo_mermaid}\n```"}

    @medir_nodo("arquitecto")
    def arquitecto_nodo(estado: OrquestadorEstado):
        print("[AGENTE] Arquitecto ejecutándose", flush=True)
        entrada = estado.get("resultado_consultor", "")
        resultado = arquitecto.invoke({
            "messages": [{"role": "user", "content": entrada_agente(estado, entrada)}]
        })
        return {"resultado_arquitecto": resultado["messages"][-1].text}

    grafo = StateGraph(OrquestadorEstado)

    grafo.add_node("clasificador", clasificar_nodo)
    grafo.add_node("consultor", consultor_nodo)
    grafo.add_node("arquitecto", arquitecto_nodo)
    grafo.add_node("disenador", disenador_nodo)
    grafo.add_node("escritor", escritor_nodo)

    grafo.add_edge(START, "clasificador")

    grafo.add_conditional_edges(
        "clasificador",
        decidir_ruta_post_clasificador,
        {"consultor": "consultor", "escritor": "escritor", "disenador": "disenador"},
    )

    grafo.add_conditional_edges(
        "consultor",
        decidir_ruta_post_consultor,
        {"escritor": "escritor", "arquitecto": "arquitecto", "end": END},
    )

    grafo.add_conditional_edges(
        "arquitecto",
        decidir_ruta_post_arquitecto,
        {"disenador": "disenador", "escritor": "escritor"},
    )

    grafo.add_edge("disenador", END)
    grafo.add_edge("escritor", END)

    if checkpointer is None:
        checkpointer = MemorySaver(serde=JsonPlusSerializer(
            allowed_msgpack_modules=[("app.rag.retrieval", "ChunkRecuperado")]
        ))
    return grafo.compile(checkpointer=checkpointer)
