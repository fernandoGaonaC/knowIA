from langchain.tools import Tool
@Tool
def arquitecto_tool(mensaje:str):
    return "Esta es una herramienta del arquitecto"
