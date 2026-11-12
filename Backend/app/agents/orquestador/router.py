from typing import Literal
from pydantic import BaseModel, Field
from state import OrquestadorEstado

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

Directrices={
   "simple": (
        "Usa un lenguaje claro y directo. Responde en máximo uno o dos"
        " párrafos concisos sin sobrecargar de tecnicismos."
    ),
    "tecnica": (
        "Usa lenguaje técnico profesional. Estructura la respuesta con"
        " subtítulos claros, pasos accionables y ejemplos concretos."
    ),
    "especializada": (
        "Actúa como un especialista senior. Usa terminología técnica rigurosa,"
        " analiza compromisos (trade-offs), casos borde y estructura la"
        " respuesta como una especificación técnica detallada."
    ),
}


def clasificador(llm):
  llm_estructurado = llm.with_structured_output(llm)

  def clasificar_nodo(estado: OrquestadorEstado):
    pregunta = estado["messages"][-1].content
    analisis = llm_estructurado.invoke(
        f"Evalúa la complejidad técnica de esta consulta: {pregunta}"
    )

    return {
        "complejidad": analisis.complejidad,
        "es_proceso": analisis.es_proceso,
        "directriz_estilo": Directrices[analisis.complejidad],
    }

  return clasificar_nodo
def decidir_ruta_post_consultor(estado: OrquestadorEstado) -> str:
  ruta = estado["ruta"]

  if ruta == "simple":
    return "escritor"
  return "arquitecto"


def decidir_ruta_post_arquitecto(estado: OrquestadorEstado) -> str:
  ruta = estado["ruta"]

  if ruta == "diagrama":
    return "disenador"
  elif ruta == "compleja":
    return "escritor"
  return "escritor"

