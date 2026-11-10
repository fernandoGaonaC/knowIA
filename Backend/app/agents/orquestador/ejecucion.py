from app.core.config import obtener_llm
from app.agents.orquestador.graph import construir_grafo

llm = obtener_llm()  
grafo = construir_grafo(llm)
llave = grafo.invoke({
    "messages": [
        {
            "type": "human",
            "content": "Investiga qué es LangGraph y explica sus ventajas."
        }
    ],
    "consultor_resultado": "",
    "resultado_escritor": ""
}).keys()




