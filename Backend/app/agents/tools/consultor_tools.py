from langchain.tools import tool
@tool
def consultar(mensaje: str) -> str:
    """Consulta información relevante para responder una pregunta."""
    return f"Resultado del consultor para: {mensaje}"   
