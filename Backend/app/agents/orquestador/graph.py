from langgraph.graph import StateGraph, START, END
from app.agents.Consultor.agent import fabricar_agente as agente_consultor
from app.agents.Escritor.agent import fabricar_agente as agente_escritor
from app.agents.Diseñador.agent import fabricar_agente as agente_disenador
from app.agents.Arquitecto.agent import fabricar_agente as agente_arquitecto
from app.agents.Orquestador.router import (
    clasificador
    ,decidir_ruta_post_arquitecto
    ,decidir_ruta_post_escritor
    ,decidir_ruta_post_consultor)
from app.agents.tools.registro import obtener_herramientas
from app.agents.Orquestador.state import OrquestadorEstado


def construir_grafo(llm):

    clasificar_nodo=clasificador(llm)
    
    def consultor_nodo(estado:OrquestadorEstado):
        resultado=consultor.invoke({"messages": estado["messages"]})
        return {
            "consultor_resultado": resultado["messages"][-1].content
        }

    def escritor_nodo(estado:OrquestadorEstado):
        resultado=escritor.invoke({
        "messages": [
                {
                    "role": "user",
                    "content": estado["consultor_resultado"]
                }
            ]
        })
        return {
        "resultado_escritor": resultado["messages"][-1].content
        }
    def disenador_nodo(estado:OrquestadorEstado):
        resultado=disenador.invoke({
        "messages": [
                {
                    "role": "user",
                    "content": estado["resultado_escritor"]
                }
            ]
        })
        return {
        "resultado_disenador": resultado["messages"][-1].content
        }

    def arquitecto_nodo(estado:OrquestadorEstado):
        resultado=arquitecto.invoke({
        "messages": [
                {
                    "role": "user",
                    "content": estado["resultado_disenador"]
                }
            ]
        })
        return {
        "resultado_arquitecto": resultado["messages"][-1].content
        }


    
    consultor_tools = obtener_herramientas("consultor")
    escritor_tools = obtener_herramientas("escritor")
    disenador_tools = obtener_herramientas("diseñador")
    arquitecto_tools = obtener_herramientas("arquitecto")

    consultor= agente_consultor(llm,consultor_tools)
    escritor= agente_escritor(llm,escritor_tools)
    disenador= agente_disenador(llm,disenador_tools)
    arquitecto= agente_arquitecto(llm,arquitecto_tools)

    grafo=StateGraph(OrquestadorEstado)

    grafo.add_node("clasificador", clasificar_nodo)
    grafo.add_node("consultor", consultor_nodo)
    grafo.add_node("arquitecto", arquitecto_nodo)
    grafo.add_node("disenador", disenador_nodo)
    grafo.add_node("escritor", escritor_nodo)



    grafo.add_edge(START, "clasificador")
    grafo.add_edge("clasificador", "consultor")

    grafo.add_conditional_edges(
        "consultor",decidir_ruta_post_consultor,
        {"escritor": "escritor", "arquitecto": "arquitecto"}
    )
    grafo.add_conditional_edges(
        "arquitecto"
        ,decidir_ruta_post_escritor,
        {"disenador": "disenador","escritor": "escritor"}
    )

   
    grafo.add_edge("disenador", "arquitecto")
    grafo.add_edge("arquitecto", END)
        


    return grafo.compile()

