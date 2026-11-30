import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.rag.generation import Fuente, RespuestaRAG
from app.rag.retrieval import ChunkRecuperado
from app.service.chat_copilot import (
    DEFAULT_COPILOT_MODEL,
    consultar_copilot,
    modelo_copilot,
)


def chunk() -> ChunkRecuperado:
    return ChunkRecuperado(
        texto="El proceso de compras inicia con el requerimiento.",
        fuente="compras.md",
        area_id="proceso",
        documento_id="compras",
        chunk_index=0,
        score=0.9,
        coleccion="proceso__nomic_768",
    )


class ChatCopilotHttpTests(unittest.TestCase):
    def test_sin_cookie_devuelve_401(self):
        cliente = TestClient(app)
        for ruta in ("/chat", "/chat/"):
            respuesta = cliente.post(ruta, json={"question": "¿Proceso?"})
            self.assertEqual(respuesta.status_code, 401)

    def test_usa_el_token_de_la_cookie_y_devuelve_fuentes(self):
        esperada = RespuestaRAG(
            respuesta="El proceso inicia con el requerimiento [1].",
            fuentes=[Fuente(1, "compras.md", "proceso", 0, 0.9)],
        )
        cliente = TestClient(app)
        cliente.cookies.set("gh_session_token", "token-de-prueba")
        with patch(
            "app.api.chat.consultar_copilot",
            return_value=esperada,
        ) as consultar:
            respuesta = cliente.post(
                "/chat",
                json={"question": "¿Proceso de compras?", "area": "proceso"},
            )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json()["content"], esperada.respuesta)
        self.assertEqual(respuesta.json()["sources"][0]["source"], "compras.md")
        consultar.assert_awaited_once_with(
            "¿Proceso de compras?", "proceso", "token-de-prueba"
        )


class ChatCopilotServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.sesion = None

        class SesionFalsa:
            def __init__(self, tools):
                self.tools = tools
                self.desconectada = False

            async def send_and_wait(self, prompt, timeout):
                resultado = await self.tools[0].handler(
                    SimpleNamespace(arguments={"consulta": "proceso de compras"})
                )
                self.resultado_herramienta = resultado
                return SimpleNamespace(
                    data=SimpleNamespace(
                        content="El proceso inicia con el requerimiento [1]."
                    )
                )

            async def disconnect(self):
                self.desconectada = True

        class ClienteFalso:
            instancia = None

            def __init__(self, **kwargs):
                self.kwargs = kwargs
                self.detenido = False
                self.sesion_kwargs = None
                ClienteFalso.instancia = self

            async def start(self):
                return None

            async def create_session(self, **kwargs):
                self.sesion_kwargs = kwargs
                self.sesion = SesionFalsa(kwargs["tools"])
                return self.sesion

            async def stop(self):
                self.detenido = True

        self.ClienteFalso = ClienteFalso

    async def test_crea_cliente_aislado_sesion_con_tool_y_cierra_cliente(self):
        with patch(
            "app.service.chat_copilot.CopilotClient", self.ClienteFalso
        ), patch(
            "app.rag.copilot_tool.recuperar_chunks", return_value=[chunk()]
        ) as recuperar:
            respuesta = await consultar_copilot(
                "¿Cómo inicia el proceso de compras?", "proceso", "token-usuario"
            )

        self.assertEqual(respuesta.fuentes[0].fuente, "compras.md")
        cliente = self.ClienteFalso.instancia
        self.assertEqual(cliente.kwargs["mode"], "empty")
        self.assertEqual(cliente.kwargs["github_token"], "token-usuario")
        self.assertFalse(cliente.kwargs["use_logged_in_user"])
        self.assertTrue(cliente.detenido)

        self.assertEqual(cliente.sesion_kwargs["model"], DEFAULT_COPILOT_MODEL)
        self.assertIn(
            "buscar_documentos_rag",
            cliente.sesion_kwargs["system_message"]["content"],
        )
        self.assertEqual(
            cliente.sesion_kwargs["available_tools"].to_list(),
            ["custom:buscar_documentos_rag"],
        )
        self.assertEqual(
            cliente.sesion_kwargs["tools"][0].name,
            "buscar_documentos_rag",
        )
        recuperar.assert_called_once_with(
            "proceso de compras", area="proceso", token="token-usuario"
        )

    async def test_modelo_configurable_por_entorno(self):
        with patch.dict(os.environ, {"COPILOT_MODEL": "gpt-5.4"}):
            self.assertEqual(modelo_copilot(), "gpt-5.4")
        with patch.dict(os.environ, {"COPILOT_MODEL": ""}):
            self.assertEqual(modelo_copilot(), DEFAULT_COPILOT_MODEL)

    async def test_sin_token_no_crea_cliente(self):
        with self.assertRaises(Exception):
            await consultar_copilot("Pregunta", token=None)


if __name__ == "__main__":
    unittest.main()
