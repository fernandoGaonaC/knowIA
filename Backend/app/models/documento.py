from pydantic import BaseModel

class Documento(BaseModel):
    id: int
    titulo: str
    contenido: str
    autor_id: int