from langgraph.graph import StateGraph, START, END
from app.agents.consultor.agent import fabricar_agente
from app.agents.escritor.agent import fabricar_agente as generar_agente
from app.agents.tools.registro import obtener_herramientas
from app.agents.orquestador.state import OrquestadorEstado


def construir_grafo(llm):
    
    def consultor_nodo(estado):
        resultado=consultor.invoke({
            "messages": estado["messages"]
        })
        return {
            "consultor_resultado": resultado["messages"][-1].content
        }

    def escritor_nodo(estado):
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


    
    consultor_tools = obtener_herramientas("consultor")
    escritor_tools = obtener_herramientas("escritor")

    consultor= fabricar_agente(llm,consultor_tools)
    escritor= generar_agente(llm,escritor_tools)

    grafo=StateGraph(OrquestadorEstado)
    grafo.add_node("consultor", consultor_nodo)
    grafo.add_node("escritor", escritor_nodo)
    grafo.add_edge(START, "consultor")
    grafo.add_edge("consultor", "escritor")
    grafo.add_edge("escritor", END)
        
    
    return grafo.compile()

