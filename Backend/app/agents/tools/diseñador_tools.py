from langchain.tools import Tool

@Tool
def diseñador_tool(mensaje:str):
    return "Esta es una herramienta del diseñador"