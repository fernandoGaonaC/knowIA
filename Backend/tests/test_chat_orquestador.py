import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from app.agents.orquestador.graph import construir_grafo
from app.main import app
from app.rag.embeddings import EmbeddingsError
from app.rag.generation import FALLBACK
from app.rag.retrieval import ChunkRecuperado, RetrievalError, recuperar_chunks
from app.service.Consulta import consultar


def chunk(fuente="manual.md"):
    return ChunkRecuperado(
        texto="El procedimiento requiere aprobación.",
        fuente=fuente,
        area_id="ventas",
        documento_id="doc",
        chunk_index=0,
        score=0.9,
        coleccion="ventas__modelo_3",
    )


def agente(respuesta):
    return Mock(invoke=Mock(return_value={"messages": [AIMessage(content=respuesta)]}))


class ChatOrquestadorTests(unittest.TestCase):
    def setUp(self):
        self.llm = Mock()
        self.clasificador = Mock()
        self.llm.with_structured_output.return_value = self.clasificador
        self.consultor = agente("Se requiere aprobación [1].")
        self.escritor = agente("Respuesta final [1].")
        self.arquitecto = agente("Diseño técnico [1].")
        self.disenador = Mock(
            invoke=Mock(return_value={
                "structured_response": SimpleNamespace(codigo_mermaid="flowchart TD\nA-->B")
            })
        )
        patches = [
            patch("app.agents.orquestador.graph.agente_consultor", return_value=self.consultor),
            patch("app.agents.orquestador.graph.agente_escritor", return_value=self.escritor),
            patch("app.agents.orquestador.graph.agente_arquitecto", return_value=self.arquitecto),
            patch("app.agents.orquestador.graph.agente_disenador", return_value=self.disenador),
        ]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        self.grafo = construir_grafo(self.llm)

    def test_rutas_generan_resultado_y_fuentes(self):
        for ruta in ("simple", "tecnica", "compleja", "diagrama"):
            with self.subTest(ruta=ruta):
                self.clasificador.invoke.return_value = SimpleNamespace(tipo_respuesta=ruta)
                self.consultor.invoke.reset_mock()
                self.escritor.invoke.reset_mock()
                self.arquitecto.invoke.reset_mock()
                self.disenador.invoke.reset_mock()
                with patch("app.agents.orquestador.graph.recuperar_chunks", return_value=[chunk()]) as buscar:
                    with patch("app.service.Consulta.obtener_grafo", return_value=self.grafo):
                        respuesta = consultar("¿Cuál es el proceso?", "ventas")
                buscar.assert_called_once_with("¿Cuál es el proceso?", area="ventas")
                self.assertEqual(respuesta.fuentes[0].fuente, "manual.md")
                self.consultor.invoke.assert_called_once()
                self.assertEqual(self.arquitecto.invoke.called, ruta != "simple")
                self.assertEqual(self.escritor.invoke.called, ruta != "diagrama")
                self.assertEqual(self.disenador.invoke.called, ruta == "diagrama")
                if ruta in ("tecnica", "compleja"):
                    entrada = self.escritor.invoke.call_args.args[0]["messages"][0]["content"]
                    self.assertIn("Diseño técnico [1].", entrada)
                if ruta == "diagrama":
                    self.assertIn("```mermaid", respuesta.respuesta)
                else:
                    self.assertEqual(respuesta.respuesta, "Respuesta final [1].")

    def test_sin_documentos_o_sin_respuesta_no_se_inventan_datos(self):
        self.clasificador.invoke.return_value = SimpleNamespace(tipo_respuesta="simple")
        for chunks, texto in (([], "sin usar"), ([chunk()], FALLBACK)):
            with self.subTest(chunks=chunks):
                self.consultor.invoke.return_value = {"messages": [AIMessage(content=texto)]}
                self.escritor.invoke.reset_mock()
                with patch("app.agents.orquestador.graph.recuperar_chunks", return_value=chunks):
                    with patch("app.service.Consulta.obtener_grafo", return_value=self.grafo):
                        respuesta = consultar("Pregunta")
                self.assertEqual(respuesta.respuesta, FALLBACK)
                self.assertEqual(respuesta.fuentes, [])
                self.escritor.invoke.assert_not_called()

    def test_websocket_con_grafo_real_y_recuperacion_simulada(self):
        self.clasificador.invoke.return_value = SimpleNamespace(tipo_respuesta="simple")
        with patch("app.agents.orquestador.graph.recuperar_chunks", return_value=[chunk()]) as buscar:
            with patch("app.service.Consulta.obtener_grafo", return_value=self.grafo):
                with TestClient(app) as cliente:
                    with cliente.websocket_connect("/chat/ws") as socket:
                        socket.send_json({"question": "Proceso", "area": "ventas"})
                        self.assertEqual(socket.receive_json()["type"], "status")
                        respuesta = socket.receive_json()
                        self.assertEqual(respuesta["type"], "answer")
                        self.assertEqual(respuesta["content"], "Respuesta final [1].")
                        self.assertEqual(respuesta["sources"][0]["source"], "manual.md")
                        socket.send_text("  ")
                        self.assertEqual(socket.receive_json()["type"], "error")
                        socket.send_text("Otra pregunta")
                        self.assertEqual(socket.receive_json()["type"], "status")
                        self.assertEqual(socket.receive_json()["type"], "answer")
        self.assertEqual(buscar.call_args_list[0].kwargs["area"], "ventas")
        self.assertIsNone(buscar.call_args_list[1].kwargs["area"])

    def test_error_de_dependencia_no_cierra_websocket(self):
        self.clasificador.invoke.return_value = SimpleNamespace(tipo_respuesta="simple")
        with patch(
            "app.agents.orquestador.graph.recuperar_chunks",
            side_effect=[EmbeddingsError("Ollama no disponible"), []],
        ):
            with patch("app.service.Consulta.obtener_grafo", return_value=self.grafo):
                with TestClient(app) as cliente:
                    with cliente.websocket_connect("/chat/ws") as socket:
                        socket.send_text("Pregunta")
                        self.assertEqual(socket.receive_json()["type"], "status")
                        self.assertEqual(socket.receive_json()["message"], "Ollama no disponible")
                        socket.send_text("Otra pregunta")
                        self.assertEqual(socket.receive_json()["type"], "status")
                        self.assertEqual(socket.receive_json()["content"], FALLBACK)

    def test_error_consultando_coleccion_por_area(self):
        with patch("app.rag.retrieval.embeber_consulta", return_value=[1.0]):
            with patch("app.rag.retrieval.client.collection_exists", side_effect=RuntimeError("Qdrant")):
                with self.assertRaises(RetrievalError):
                    recuperar_chunks("Pregunta", area="ventas")


if __name__ == "__main__":
    unittest.main()
