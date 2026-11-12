from tools.consultor_tools import consultar
from tools.escritor_tools import generar_documento  
from tools.diseñador_tools import diseñador_tool
from tools.arquitecto_tools import arquitecto_tool

TOOL_REGISTRY = {
    "consultor":[
        consultar
    ],
    "escritor":[
        generar_documento
    ],
    "diseñador":[
        diseñador_tool
    ],
    "arquitecto":[
        arquitecto_tool
    ]
    
}
def obtener_herramientas(rol: str):
    return TOOL_REGISTRY.get(rol, [])