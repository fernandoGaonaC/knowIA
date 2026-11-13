from app.agents.orquestador.ejecucion import obtener_grafo
from app.agents.orquestador.state import OrquestadorEstado
from app.rag.generation import RespuestaRAG, construir_respuesta
from langchain_core.messages import HumanMessage

def consultar(pregunta: str, area: str | None = None) -> RespuestaRAG:
    estado_inicial: OrquestadorEstado = {
        "messages": [HumanMessage(content=pregunta)],
        "area": area,
    }

    resultado = obtener_grafo().invoke(estado_inicial)

    contenido = (
        resultado.get("resultado_disenador")
        or resultado.get("resultado_escritor")
        or resultado.get("resultado_arquitecto")
        or resultado.get("consultor_resultado")
        or ""
    )
    return construir_respuesta(contenido, resultado.get("chunks", []))
