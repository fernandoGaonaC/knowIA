import hashlib
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.Usuarios import router
from app.service import usuarios


class RegistroColaboradoresTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        database = Path(self.temporary.name) / "usuarios.sqlite3"
        self.patch = patch.object(usuarios, "DATABASE_PATH", database)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        app = FastAPI()
        app.include_router(router)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.payload = {
            "nombre": " Ana Pérez ",
            "email": " ANA@example.com ",
            "password": "clave-de-prueba",
        }

    def test_registro_persistente_con_id_y_password_hash(self):
        response = self.client.post("/usuarios/", json=self.payload)
        self.assertEqual(response.status_code, 201)
        usuario = response.json()["usuario"]
        self.assertEqual(usuario, {"id": 1, "nombre": "Ana Pérez", "email": "ana@example.com"})
        self.assertEqual(usuarios.obtener_usuario(1), usuario)
        with closing(sqlite3.connect(usuarios.DATABASE_PATH)) as connection:
            stored = connection.execute("SELECT password_hash FROM usuarios").fetchone()[0]
        algorithm, n, r, p, salt, digest = stored.split("$")
        self.assertEqual(algorithm, "scrypt")
        expected = hashlib.scrypt(
            self.payload["password"].encode(), salt=bytes.fromhex(salt),
            n=int(n), r=int(r), p=int(p),
        ).hex()
        self.assertEqual(digest, expected)
        self.assertNotIn(self.payload["password"], stored)
        self.assertNotIn("password", response.text)

    def test_email_duplicado_y_validacion(self):
        self.client.post("/usuarios/", json=self.payload)
        response = self.client.post("/usuarios/", json={**self.payload, "email": "ana@example.com"})
        self.assertEqual(response.status_code, 409)
        for changes in ({"nombre": " "}, {"email": "invalido"}, {"password": "corta"}):
            with self.subTest(changes=changes):
                response = self.client.post("/usuarios/", json={**self.payload, **changes})
                self.assertEqual(response.status_code, 422)
        self.assertEqual(len(usuarios.listar_usuarios()), 1)

    def test_crud_sin_exponer_password(self):
        self.client.post("/usuarios/", json=self.payload)
        response = self.client.get("/usuarios/")
        self.assertEqual(response.json()["usuarios"][0]["id"], 1)
        self.assertNotIn("password", response.text)
        updated = self.client.put("/usuarios/1", json={**self.payload, "nombre": "Ana"})
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(self.client.get("/usuarios/1").json()["usuario"]["nombre"], "Ana")
        self.assertEqual(self.client.delete("/usuarios/1").status_code, 200)
        self.assertEqual(self.client.get("/usuarios/1").status_code, 404)
        self.assertEqual(self.client.put("/usuarios/1", json=self.payload).status_code, 404)
        self.assertEqual(self.client.delete("/usuarios/1").status_code, 404)


if __name__ == "__main__":
    unittest.main()
