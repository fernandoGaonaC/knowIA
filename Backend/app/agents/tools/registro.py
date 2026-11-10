from tools.consultor_tools import consultar
from tools.escritor_tools import generar_documento  

TOOL_REGISTRY = {
    "consultor":[
        consultar
    ],
    "escritor":[
        generar_documento
    ]
}
def obtener_herramientas(rol: str):
    return TOOL_REGISTRY.get(rol, [])