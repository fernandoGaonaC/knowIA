"""Esquemas Pydantic de usuario.

``services/usuarios.py`` ya importaba ``UsuarioRegistro`` desde
``app.models.usuario``, pero ese módulo nunca existió. Al ser un esquema de
entrada (no una entidad ORM) vive en ``app.schemas``.
"""

from pydantic import BaseModel, SecretStr


class UsuarioRegistro(BaseModel):
    nombre: str
    email: str
    password: SecretStr
