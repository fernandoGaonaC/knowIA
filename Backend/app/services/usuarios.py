import hashlib
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from app.schemas.usuario import UsuarioRegistro

DATABASE_PATH = Path(__file__).resolve().parents[2] / "data" / "usuarios.sqlite3"


class CorreoDuplicado(Exception):
    pass


@contextmanager
def conexion():
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS usuarios (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    nombre TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL
                )"""
            )
            yield connection
    finally:
        connection.close()


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=16384, r=8, p=1
    )
    return f"scrypt$16384$8$1${salt.hex()}${digest.hex()}"


def listar_usuarios():
    with conexion() as connection:
        rows = connection.execute("SELECT id, nombre, email FROM usuarios ORDER BY id")
        return [dict(row) for row in rows]


def obtener_usuario(usuario_id: int):
    with conexion() as connection:
        row = connection.execute(
            "SELECT id, nombre, email FROM usuarios WHERE id = ?", (usuario_id,)
        ).fetchone()
        return dict(row) if row else None


def guardar_usuario(usuario: UsuarioRegistro, usuario_id: int | None = None):
    password_hash = hash_password(usuario.password.get_secret_value())
    try:
        with conexion() as connection:
            if usuario_id is None:
                cursor = connection.execute(
                    "INSERT INTO usuarios (nombre, email, password_hash) VALUES (?, ?, ?)",
                    (usuario.nombre, usuario.email, password_hash),
                )
                usuario_id = cursor.lastrowid
            else:
                cursor = connection.execute(
                    "UPDATE usuarios SET nombre = ?, email = ?, password_hash = ? WHERE id = ?",
                    (usuario.nombre, usuario.email, password_hash, usuario_id),
                )
                if cursor.rowcount == 0:
                    return None
            return {"id": usuario_id, "nombre": usuario.nombre, "email": usuario.email}
    except sqlite3.IntegrityError as error:
        raise CorreoDuplicado from error


def eliminar_usuario(usuario_id: int):
    with conexion() as connection:
        cursor = connection.execute("DELETE FROM usuarios WHERE id = ?", (usuario_id,))
        return cursor.rowcount > 0
