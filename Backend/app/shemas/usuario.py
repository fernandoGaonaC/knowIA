from pydantic import BaseModel
class Usuario(BaseModel):
    id: int
    nombre: str
    email: str

class UsuarioResponse(Usuario):
    pass
    
class UsuarioRequest(Usuario):  
    pass