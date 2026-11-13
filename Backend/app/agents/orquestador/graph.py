from langgraph.graph import StateGraph, START, END
from app.agents.consultor.agent import fabricar_agente as agente_consultor
from app.agents.escritor.agent import fabricar_agente as agente_escritor
from app.agents.Diseñador.agent import fabricar_agente_disenador as agente_disenador
from app.agents.Arquitecto.agent import fabricar_agente as agente_arquitecto
from app.agents.orquestador.router import (
    clasificador,
    decidir_ruta_post_arquitecto,
    decidir_ruta_post_escritor,
    decidir_ruta_post_consultor,
)
from app.agents.orquestador.state import OrquestadorEstado
from app.rag.generation import FALLBACK, _construir_prompt
from app.rag.retrieval import recuperar_chunks


def construir_grafo(llm):
    consultor = agente_consultor(llm, [])
    escritor = agente_escritor(llm, [])
    disenador = agente_disenador(llm, [])
    arquitecto = agente_arquitecto(llm, [])

    clasificar_nodo = clasificador(llm)


    def consultor_nodo(estado: OrquestadorEstado):
        pregunta = estado["messages"][-1].content
        chunks = recuperar_chunks(pregunta, area=estado.get("area"))
        if not chunks:
            return {"chunks": [], "consultor_resultado": FALLBACK}
        resultado = consultor.invoke({
            "messages": [{"role": "user", "content": _construir_prompt(pregunta, chunks)}]
        })
        return {"chunks": chunks, "consultor_resultado": resultado["messages"][-1].content}

    def entrada_agente(estado: OrquestadorEstado, contenido: str) -> str:
        return (
            f"Pregunta original: {estado['messages'][-1].content}\n"
            f"Directriz: {estado['directriz_estilo']}\n"
            "Trabaja únicamente con el contenido proporcionado, sin inventar datos. "
            "Conserva las referencias [n] a las fuentes.\n\n"
            f"Contenido:\n{contenido}"
        )

    def escritor_nodo(estado: OrquestadorEstado):
        entrada = (
            estado.get("resultado_arquitecto")
            or estado.get("consultor_resultado")
            or estado["messages"][-1].content
        )
        resultado = escritor.invoke({"messages": [{"role": "user", "content": entrada_agente(estado, entrada)}]})
        return {"resultado_escritor": resultado["messages"][-1].content}

    def disenador_nodo(estado: OrquestadorEstado):
        entrada = (
            estado.get("resultado_escritor")
            or estado.get("resultado_arquitecto")
            or estado.get("consultor_resultado", "")
        )
        resultado = disenador.invoke({"messages": [{"role": "user", "content": entrada_agente(estado, entrada)}]})
        diagrama = resultado["structured_response"]
        return {"resultado_disenador": f"```mermaid\n{diagrama.codigo_mermaid}\n```"}

    def arquitecto_nodo(estado: OrquestadorEstado):
        entrada = (
            estado.get("resultado_disenador")
            or estado.get("resultado_escritor")
            or estado.get("consultor_resultado", "")
        )
        resultado = arquitecto.invoke({"messages": [{"role": "user", "content": entrada_agente(estado, entrada)}]})
        return {"resultado_arquitecto": resultado["messages"][-1].content}

    grafo = StateGraph(OrquestadorEstado)

    grafo.add_node("clasificador", clasificar_nodo)
    grafo.add_node("consultor", consultor_nodo)
    grafo.add_node("arquitecto", arquitecto_nodo)
    grafo.add_node("disenador", disenador_nodo)
    grafo.add_node("escritor", escritor_nodo)

    grafo.add_edge(START, "clasificador")
    grafo.add_edge("clasificador", "consultor")

    grafo.add_conditional_edges(
        "consultor",
        decidir_ruta_post_consultor,
        {"escritor": "escritor", "arquitecto": "arquitecto", "end": END},
    )

    grafo.add_conditional_edges(
        "escritor",
        decidir_ruta_post_escritor,
        {"disenador": "disenador", "end": END},
    )

    grafo.add_conditional_edges(
        "arquitecto",
        decidir_ruta_post_arquitecto,
        {"disenador": "disenador", "escritor": "escritor", "end": END},
    )

    grafo.add_edge("disenador", END)

    return grafo.compile()
