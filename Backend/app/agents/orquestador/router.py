from typing import Literal
from pydantic import BaseModel, Field
from app.agents.orquestador.state import OrquestadorEstado
from app.rag.generation import FALLBACK


class TipoRespuesta(BaseModel):
    tipo_respuesta: Literal["simple", "tecnica", "compleja", "diagrama"] = Field(
        description=(
            "Clasifica la consulta del usuario según su complejidad: "
            "'simple' para definiciones directas o preguntas cortas; "
            "'tecnica' para explicaciones detalladas sobre un tema específico o"
            " fragmentos de código; "
            "'compleja' para problemas que requieren múltiples pasos,"
            " arquitectura profunda o combinar varios conceptos; "
            "'diagrama' cuando el usuario pide o necesita un esquema visual,"
            " flujo o mapa."
        )
    )


Directrices = {
    "simple": (
        "Usa un lenguaje claro y directo. Responde en máximo uno o dos"
        " párrafos concisos sin sobrecargar de tecnicismos."
    ),
    "tecnica": (
        "Usa lenguaje técnico profesional. Estructura la respuesta con"
        " subtítulos claros, pasos accionables y ejemplos concretos."
    ),
    "compleja": (
        "Actúa como un especialista senior. Usa terminología técnica rigurosa,"
        " analiza compromisos (trade-offs), casos borde y estructura la"
        " respuesta como una especificación técnica detallada."
    ),
    "diagrama": (
        "Estructura la información de forma visual y secuencial, ideal para"
        " representar flujos, arquitecturas o mapas conceptuales."
    ),
}


def clasificador(llm):
    llm_estructurado = llm.with_structured_output(TipoRespuesta)

    def clasificar_nodo(estado: OrquestadorEstado):
        pregunta = estado["messages"][-1].content
        analisis = llm_estructurado.invoke(
            f"Evalúa la complejidad técnica de esta consulta: {pregunta}"
        )
        tipo = analisis.tipo_respuesta

        return {
            "ruta": tipo,
            "directriz_estilo": Directrices[tipo],
        }

    return clasificar_nodo


def decidir_ruta_post_consultor(estado: OrquestadorEstado) -> str:
    if not estado.get("chunks") or estado.get("consultor_resultado", "").strip() == FALLBACK:
        return "end"
    ruta = estado["ruta"]

    if ruta == "simple":
        return "escritor"
    return "arquitecto"


def decidir_ruta_post_arquitecto(estado: OrquestadorEstado) -> str:
    ruta = estado["ruta"]

    if ruta == "diagrama":
        return "disenador"
    return "escritor"


def decidir_ruta_post_escritor(estado: OrquestadorEstado) -> str:
    ruta = estado["ruta"]

    if ruta == "diagrama":
        return "disenador"
    return "end"
