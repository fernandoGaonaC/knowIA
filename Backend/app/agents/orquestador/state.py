from typing import Annotated, Literal, TypedDict
from langchain_core.messages import AnyMessage
from langgraph.graph import add_messages
from app.rag.retrieval import ChunkRecuperado

class OrquestadorEstado(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    area: str | None
    chunks: list[ChunkRecuperado]
    ruta: Literal["simple", "tecnica", "compleja", "diagrama"]
    directriz_estilo: str
    consultor_resultado: str
    resultado_escritor: str
    resultado_arquitecto: str
    resultado_disenador: str
