from langchain_core.tools import tool

@tool
def diseñador_tool(mensaje:str):
    """Proporciona una herramienta de apoyo para el diseñador."""
    return "Esta es una herramienta del diseñador"