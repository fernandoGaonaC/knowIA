from fastapi import APIRouter, HTTPException

from app.models.usuario import Usuario, UsuarioRegistro
from app.service import usuarios

router = APIRouter(prefix="/usuarios", tags=["usuarios"])


@router.get("/", response_model=dict[str, list[Usuario]])
def get_usuarios():
    return {"usuarios": usuarios.listar_usuarios()}


@router.get("/{usuario_id}", response_model=dict[str, Usuario])
def get_usuario(usuario_id: int):
    usuario = usuarios.obtener_usuario(usuario_id)
    if usuario is None:
        raise HTTPException(status_code=404, detail="Colaborador no encontrado.")
    return {"usuario": usuario}


@router.post("/", response_model=dict[str, Usuario], status_code=201)
def create_usuario(usuario: UsuarioRegistro):
    try:
        return {"usuario": usuarios.guardar_usuario(usuario)}
    except usuarios.CorreoDuplicado:
        raise HTTPException(status_code=409, detail="Este correo ya está registrado.") from None


@router.put("/{usuario_id}", response_model=dict[str, Usuario])
def update_usuario(usuario_id: int, usuario: UsuarioRegistro):
    try:
        resultado = usuarios.guardar_usuario(usuario, usuario_id)
    except usuarios.CorreoDuplicado:
        raise HTTPException(status_code=409, detail="Este correo ya está registrado.") from None
    if resultado is None:
        raise HTTPException(status_code=404, detail="Colaborador no encontrado.")
    return {"usuario": resultado}


@router.delete("/{usuario_id}")
def delete_usuario(usuario_id: int):
    if not usuarios.eliminar_usuario(usuario_id):
        raise HTTPException(status_code=404, detail="Colaborador no encontrado.")
    return {"message": f"Usuario {usuario_id} deleted"}