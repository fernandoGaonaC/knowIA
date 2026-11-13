from app.agents.tools.consultor_tools import buscar_documentos_rag
from app.agents.tools.escritor_tools import generar_documento
from app.agents.tools.diseñador_tools import diseñador_tool
from app.agents.tools.arquitecto_tools import arquitecto_tool

TOOL_REGISTRY = {
    "consultor": [
        buscar_documentos_rag
    ],
    "escritor": [
        generar_documento
    ],
    "diseñador": [
        diseñador_tool
    ],
    "arquitecto": [
        arquitecto_tool
    ]
}


def obtener_herramientas(rol: str):
    return TOOL_REGISTRY.get(rol, [])
