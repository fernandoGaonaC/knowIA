from typing import Annotated, Literal, TypedDict, Optional
from langchain_core.messages import AnyMessage
from langgraph.graph import add_messages


class OrquestadorEstado(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]

    tipo_respuesta: Literal["simple","tecnica","compleja","diagrama"] 
    es_proceso:bool
    directriz_estilo: Optional[str]
    resultado_escritor: Optional[str]
    resultado_consultor: Optional[str]
    resultado_arquitecto: Optional[str]
    resultado_diseñador: Optional[str]