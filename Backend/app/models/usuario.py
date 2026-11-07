import re

from pydantic import BaseModel, Field, SecretStr, field_validator


class UsuarioDatos(BaseModel):
    nombre: str = Field(min_length=1, max_length=120)
    email: str

    @field_validator("nombre")
    @classmethod
    def validar_nombre(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Ingresa el nombre del colaborador.")
        return value

    @field_validator("email")
    @classmethod
    def validar_email(cls, value: str) -> str:
        value = value.strip().lower()
        if len(value) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("Ingresa un correo electrónico válido.")
        return value


class UsuarioRegistro(UsuarioDatos):
    password: SecretStr = Field(min_length=8, max_length=128)


class Usuario(UsuarioDatos):
    id: int