from langchain_core.tools import tool


@tool
def arquitecto_tool(mensaje:str):
    """Proporciona una herramienta de apoyo para el arquitecto."""
    return "Esta es una herramienta del arquitecto"
