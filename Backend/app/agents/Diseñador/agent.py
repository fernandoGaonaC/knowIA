from typing import Any

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableLambda
from loguru import logger
from pydantic import BaseModel, Field


class DiagramaMermaid(BaseModel):
    tipo: str = Field(
        description=(
            "Tipo de diagrama: flowchart, sequenceDiagram, erDiagram o "
            "classDiagram"
        )
    )
    codigo_mermaid: str = Field(
        description=(
            "Código Mermaid válido, sin las etiquetas ```mermaid ni ```"
        )
    )


PROMPT_SISTEMA = """
Eres un Arquitecto y Diseñador Visual de Software especializado en traducir procesos, arquitecturas y flujos técnicos a diagramas en sintaxis Mermaid.js.

TU OBJETIVO:
Analizar la explicación final proporcionada e identificar únicamente los actores, pasos, decisiones y flujos que aparecen en ella para representarlos visualmente.

REGLAS ESTRICTAS:
1. Fidelidad al texto:
   - Usa solo pasos, responsables y decisiones mencionados en la explicación.
   - No inventes etapas, áreas ni actores.
   - No incluyas nombres de agentes internos del sistema (Orquestador, Clasificador, Consultor, Arquitecto, Escritor, Diseñador).
2. Selección del tipo de diagrama:
   - Usa `flowchart TD` (o `LR`) para procesos, flujos de trabajo y toma de decisiones.
   - Usa `sequenceDiagram` para interacciones entre servicios, APIs, usuarios o agentes en el tiempo.
   - Usa `erDiagram` para modelos de datos y bases de datos.
   - Usa `classDiagram` para estructuras orientadas a objetos.
3. Evita errores de parseo (CRÍTICO):
   - Encierra SIEMPRE los textos de los nodos entre comillas dobles. Ejemplo correcto: `A["Proceso de validación (API)"]` | Ejemplo incorrecto: `A[Proceso de validación (API)]`.
   - No uses caracteres especiales sin comillas (`()`, `{}`, `[]`, `:`, `;`) dentro de las etiquetas de los nodos.
   - Usa identificadores de nodo cortos y sin espacios ni tildes (ej. `N1`, `AuthService`, `DB_SQL`).
   - Cada nodo debe declararse una sola vez. No redefinas un nodo con otra etiqueta.
   - Cada arista debe tener origen y destino. No dejes una flecha al final de la línea sin nodo destino.
   - No incluyas listas de referencias, citas `[1]`, rutas de archivo ni líneas de texto suelto dentro del diagrama.
4. Claridad visual:
   - Mantén entre 5 y 15 nodos por diagrama para que sea legible en un chat. Si el proceso es muy extenso, agrupa pasos lógicos usando `subgraph`.
   - Etiqueta las flechas de decisión claramente (ej. `-->|"Sí"|`, `-->|"Error 401"|`).

FORMATO DE SALIDA (OBLIGATORIO):
- Devuelve un objeto JSON con exactamente dos campos: `tipo` y `codigo_mermaid`.
- `tipo` debe ser uno de: `flowchart`, `sequenceDiagram`, `erDiagram`, `classDiagram`.
- `codigo_mermaid` debe contener el código completo, empezando por el tipo de diagrama (por ejemplo `flowchart TD`) y sin cercas ``` ni texto adicional.
- No añadas explicaciones antes ni después del JSON.

Ejemplo de estructura del campo `codigo_mermaid` (no copies estos nodos ni los sustituyas por los de la explicación):
flowchart TD
    A["Inicio"] --> B["Validar solicitud"]
    B --> C{"¿Cumple requisitos?"}
    C -->|"Sí"| D["Aprobar solicitud"]
    C -->|"No"| E["Devolver solicitud"]
    D --> F(["Fin"])
"""


def _mensajes(entrada: Any) -> list[Any]:
    """Normaliza la entrada al historial que espera el modelo."""
    if isinstance(entrada, dict):
        mensajes = entrada.get("messages", [])
    else:
        mensajes = entrada
    if isinstance(mensajes, (str, BaseMessage)):
        mensajes = [mensajes]
    return [
        HumanMessage(content=mensaje)
        if isinstance(mensaje, str)
        else mensaje
        for mensaje in mensajes
    ]


def fabricar_agente_disenador(llm, tools=None):
    """Cadena de salida estructurada del agente diseñador.

    ``ChatGitHubCopilot`` no implementa ``bind_tools``, por lo que
    ``ToolStrategy`` fallaba en la primera invocación con
    ``NotImplementedError``. Esta implementación usa
    ``with_structured_output``: el modelo recibe el esquema de
    :class:`DiagramaMermaid` en el prompt y la respuesta se valida con
    Pydantic, sin tool calling.

    ``tools`` se acepta por compatibilidad con la firma anterior y se ignora:
    el diseñador no necesita herramientas para generar un diagrama.
    """
    if tools:
        logger.bind(agente="disenador").warning(
            "El diseñador no usa herramientas; se ignoran las tools recibidas."
        )

    estructurado = llm.with_structured_output(DiagramaMermaid)

    def preparar(entrada: Any) -> list[Any]:
        return [SystemMessage(content=PROMPT_SISTEMA), *_mensajes(entrada)]

    return RunnableLambda(preparar) | estructurado
