from pydantic import BaseModel

class Area(BaseModel):
    id: int
    nombre: str

class AreaResponse(Area):
    pass

class AreaRequest(Area):
    pass