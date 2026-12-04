from typing import Annotated, Literal, TypedDict
from langchain_core.messages import AnyMessage
from langgraph.graph import add_messages
from app.rag.retrieval.retriever import ChunkRecuperado

class OrquestadorEstado(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    area: str | None
    chunks: list[ChunkRecuperado]
    tipo_respuesta: Literal["simple", "tecnica", "compleja", "diagrama"]
    pide_diagrama: bool
    es_proceso: bool
    necesita_rag: bool
    area_contexto: str | None
    directriz_estilo: str
    consulta_busqueda: str
    resultado_consultor: str
    resultado_escritor: str
    resultado_diseñador: str
