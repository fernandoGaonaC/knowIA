import sys
import os
from langchain_core.messages import HumanMessage
import json

ruta_backend = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ruta_backend not in sys.path:
    sys.path.insert(0, ruta_backend)

from app.agents.orquestador.graph import construir_grafo
from app.core.config import obtener_llm
# 2. Importaciones limpias utilizando la raíz absoluta 'app'

if __name__ == "__main__":
    print("🚀 Inicializando el LLM y el Grafo de Agentes...")
    
    llm = obtener_llm()
    grafo = construir_grafo(llm)

    print("🤖 Ejecutando el flujo de agentes...")


    resultado = grafo.invoke({
    "messages": [   
        HumanMessage(
            content="Investiga qué es LangGraph y explica sus ventajas."
        )
    ],
    "consultor_resultado": "",
    "resultado_escritor": ""
})
    resultado_escritor = json.loads(resultado.get("resultado_escritor", "{}"))
    
    print(resultado_escritor[text])
    print("=======================================")
    print(resultado.get("resultado_escritor", "No se generó resultado."))
