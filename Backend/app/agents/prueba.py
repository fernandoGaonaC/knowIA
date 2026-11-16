import sys
import os
from langchain_core.messages import HumanMessage
import json

ruta_backend = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ruta_backend not in sys.path:
    sys.path.insert(0, ruta_backend)

from app.agents.orquestador.graph import construir_grafo
from app.core.config_local import obtener_llm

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
        "resultado_consultor": "",
        "resultado_escritor": ""
    }, config={"configurable": {"thread_id": "prueba"}})
    
    # 🛠️ CONTROL DE ERRORES PARA MODELOS LOCALES (OLLAMA)
    # Evita que el script muera si Ollama no devuelve un JSON perfectamente formateado
    try:
        resultado_escritor = json.loads(resultado.get("resultado_escritor", "{}"))
        # CORRECCIÓN: Se envuelve "text" entre comillas y se usa .get() para evitar KeyErrors
        texto_final = resultado_escritor.get("text", "No se encontró la clave 'text' en el JSON.")
        print("\n📝 Texto final extraído:")
        print(texto_final)
    except json.JSONDecodeError:
        print("\n⚠️ El resultado del escritor no era un JSON válido (Ollama respondió en texto plano):")
        print(resultado.get("resultado_escritor"))
        
    print("=======================================")
    print("📦 Estado completo de 'resultado_escritor':")
    print(resultado.get("resultado_escritor", "No se generó resultado."))
