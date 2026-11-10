from langchain_core.tools import tool

@tool
def generar_documento(contenido: str) -> str:
    """Genera un documento a partir de un contenido."""

    # Aquí conectas tu generador de documentos.
    return f"Documento generado: {contenido}"