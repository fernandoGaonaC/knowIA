import unittest
import asyncio
from threading import Barrier, Event
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage
from ollama import ChatResponse, Message as OllamaMessage

from app.agents.orquestador.graph import construir_grafo
from app.core.config_local import obtener_llm
from app.main import app
from app.rag.embeddings import EmbeddingsError
from app.rag.generation import FALLBACK
from app.rag.retrieval import (
    ChunkRecuperado, RetrievalError, _colecciones_compatibles, recuperar_chunks,
)
from app.service.Consulta import consultar, consultar_stream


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


class ConfigOllamaTests(unittest.TestCase):
    def test_keep_alive_se_envia_como_entero_a_ollama(self):
        llm = obtener_llm()
        respuesta = ChatResponse(
            model=llm.model,
            message=OllamaMessage(role="assistant", content="Respuesta"),
            done=True,
        )
        with patch.object(llm._client, "chat", return_value=iter([respuesta])) as chat:
            self.assertEqual(llm.invoke("Pregunta").content, "Respuesta")
        self.assertIs(type(chat.call_args.kwargs["keep_alive"]), int)
        self.assertEqual(chat.call_args.kwargs["keep_alive"], -1)


class ChatOrquestadorTests(unittest.TestCase):
    def setUp(self):
        self.llm = Mock()
        self.clasificador = Mock()
        self.llm.with_structured_output.return_value = self.clasificador
        self.escritor = agente("Respuesta final [1].")
        self.arquitecto = agente("Diseño técnico [1].")
        self.disenador = Mock(
            invoke=Mock(return_value={
                "structured_response": SimpleNamespace(codigo_mermaid="flowchart TD\nA-->B")
            })
        )
        patches = [
            patch("app.service.metricas_consulta._guardar_registro"),
            patch("app.agents.orquestador.graph.agente_escritor", return_value=self.escritor),
            patch("app.agents.orquestador.graph.agente_arquitecto", return_value=self.arquitecto),
            patch("app.agents.orquestador.graph.agente_disenador", return_value=self.disenador),
        ]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        self.grafo = construir_grafo(self.llm)

    def clasificar(self, tipo="simple", necesita_rag=True, es_proceso=False):
        self.clasificador.invoke.return_value = SimpleNamespace(
            tipo_respuesta=tipo, necesita_rag=necesita_rag, es_proceso=es_proceso,
        )

    def recibir_respuesta(self, socket):
        eventos = []
        while True:
            evento = socket.receive_json()
            eventos.append(evento)
            if evento["type"] != "status":
                return evento, eventos

    def test_rutas_generan_resultado_y_fuentes(self):
        for ruta in ("simple", "tecnica", "compleja", "diagrama"):
            with self.subTest(ruta=ruta):
                self.clasificar(ruta)
                self.escritor.invoke.reset_mock()
                self.arquitecto.invoke.reset_mock()
                self.disenador.invoke.reset_mock()
                with patch("app.agents.orquestador.graph.recuperar_chunks", return_value=[chunk()]) as buscar:
                    with patch("app.service.Consulta.obtener_grafo", return_value=self.grafo):
                        respuesta = consultar("¿Cuál es el proceso?", "ventas")
                buscar.assert_called_once_with("¿Cuál es el proceso?", area="ventas")
                self.assertEqual(respuesta.fuentes[0].fuente, "manual.md")
                self.assertEqual(self.arquitecto.invoke.called, ruta != "simple")
                self.escritor.invoke.assert_called_once()
                self.assertEqual(self.disenador.invoke.called, ruta == "diagrama")
                if ruta in ("tecnica", "compleja"):
                    entrada = self.escritor.invoke.call_args.args[0]["messages"][0]["content"]
                    self.assertIn("Diseño técnico [1].", entrada)
                if ruta == "diagrama":
                    self.assertIn("Respuesta final [1].", respuesta.respuesta)
                    self.assertIn("```mermaid", respuesta.respuesta)
                else:
                    self.assertEqual(respuesta.respuesta, "Respuesta final [1].")

    def test_sin_documentos_o_sin_respuesta_no_se_inventan_datos(self):
        self.clasificar()
        for chunks, texto in (([], "sin usar"), ([chunk()], FALLBACK)):
            with self.subTest(chunks=chunks):
                self.escritor.invoke.return_value = {"messages": [AIMessage(content=texto)]}
                self.escritor.invoke.reset_mock()
                with patch("app.agents.orquestador.graph.recuperar_chunks", return_value=chunks):
                    with patch("app.service.Consulta.obtener_grafo", return_value=self.grafo):
                        respuesta = consultar("Pregunta")
                self.assertEqual(respuesta.respuesta, FALLBACK)
                self.assertEqual(respuesta.fuentes, [])
                self.assertEqual(self.escritor.invoke.called, bool(chunks))

    def test_consultor_solo_recupera_y_formatea_sin_llm(self):
        self.clasificar()
        config = {"configurable": {"thread_id": str(uuid4())}}
        with patch("app.agents.orquestador.graph.recuperar_chunks", return_value=[chunk()]):
            updates = list(self.grafo.stream(
                {"messages": [HumanMessage(content="Proceso")], "area": "ventas"},
                config=config, stream_mode="updates",
            ))
        consultor = next(update["consultor"] for update in updates if "consultor" in update)
        self.assertIn("CONTEXTO:", consultor["resultado_consultor"])
        self.assertIn(chunk().texto, consultor["resultado_consultor"])
        self.assertNotIn("messages", consultor)
        self.assertEqual([next(iter(update)) for update in updates],
                         ["clasificador", "consultor", "escritor"])

    def test_historial_evitar_rag_y_no_reutilizar_diagrama(self):
        self.clasificar("diagrama")
        session = str(uuid4())
        with patch("app.agents.orquestador.graph.recuperar_chunks", return_value=[chunk()]) as buscar:
            with patch("app.service.Consulta.obtener_grafo", return_value=self.grafo):
                primera = consultar("Dibuja el proceso", "ventas", session)
                self.assertIn("```mermaid", primera.respuesta)
                self.clasificar(necesita_rag=False)
                self.escritor.invoke.return_value = {
                    "messages": [AIMessage(content="Resumen del proceso [1].")]
                }
                segunda = consultar("Resume la respuesta anterior", "ventas", session)
        buscar.assert_called_once()
        self.assertEqual(segunda.respuesta, "Resumen del proceso [1].")
        self.assertEqual(segunda.fuentes[0].fuente, "manual.md")
        estado = self.grafo.get_state({"configurable": {"thread_id": session}}).values
        self.assertEqual(estado["resultado_diseñador"], "")
        self.assertEqual(estado["resultado_arquitecto"], "")
        self.assertFalse(estado["necesita_rag"])
        self.assertTrue(any(m.type == "ai" for m in estado["messages"]))
        self.assertTrue(all("```mermaid" not in m.content for m in estado["messages"]))
        self.assertIn("Respuesta final [1].",
                      self.clasificador.invoke.call_args.args[0])

    def test_sesiones_aisladas_y_cambio_de_area_requieren_rag(self):
        self.clasificar(necesita_rag=False)
        with patch("app.agents.orquestador.graph.recuperar_chunks", return_value=[chunk()]) as buscar:
            with patch("app.service.Consulta.obtener_grafo", return_value=self.grafo):
                consultar("Proceso", "ventas", "sesion-a")
                consultar("Resume", "ventas", "sesion-a")
                consultar("Resume", "ventas", "sesion-b")
                consultar("Proceso", "finanzas", "sesion-a")
        self.assertEqual(buscar.call_count, 3)
        self.assertEqual(buscar.call_args.kwargs["area"], "finanzas")

    def test_escritor_y_disenador_en_paralelo(self):
        for tipo, proceso in (("diagrama", False), ("simple", True)):
            with self.subTest(tipo=tipo, proceso=proceso):
                self.clasificar(tipo, es_proceso=proceso)
                barrera = Barrier(2)

                def escribir(_):
                    barrera.wait(timeout=5)
                    return {"messages": [AIMessage(content="Texto [1].")]}

                def dibujar(_):
                    barrera.wait(timeout=5)
                    return {"structured_response": SimpleNamespace(codigo_mermaid="flowchart TD\nA-->B")}

                self.escritor.invoke.side_effect = escribir
                self.disenador.invoke.side_effect = dibujar
                with patch("app.agents.orquestador.graph.recuperar_chunks", return_value=[chunk()]):
                    with patch("app.service.Consulta.obtener_grafo", return_value=self.grafo):
                        respuesta = consultar("Proceso")
                self.assertIn("Texto [1].", respuesta.respuesta)
                self.assertIn("```mermaid", respuesta.respuesta)

    def test_historial_reciente_acotado_y_mermaid_excluido(self):
        self.clasificar()
        self.escritor.invoke.return_value = {
            "messages": [AIMessage(content="Texto [1].\n```mermaid\nA-->B\n```")]
        }
        with patch("app.agents.orquestador.graph.recuperar_chunks", return_value=[chunk()]):
            with patch("app.service.Consulta.obtener_grafo", return_value=self.grafo):
                for _ in range(6):
                    consultar("Pregunta", session_id="historial")
        estado = self.grafo.get_state({"configurable": {"thread_id": "historial"}}).values
        self.assertLessEqual(len(estado["messages"]), 9)
        self.assertEqual(estado["messages"][-1].content, "Texto [1].")

    def test_diagrama_desde_historial_salta_rag_y_arquitecto(self):
        self.clasificar()
        with patch("app.agents.orquestador.graph.recuperar_chunks", return_value=[chunk()]) as buscar:
            with patch("app.service.Consulta.obtener_grafo", return_value=self.grafo):
                consultar("Proceso", session_id="diagrama-historial")
                self.clasificar("diagrama", necesita_rag=False)
                self.arquitecto.invoke.reset_mock()
                resultado = consultar("Dibuja lo anterior", session_id="diagrama-historial")
        buscar.assert_called_once()
        self.arquitecto.invoke.assert_not_called()
        self.assertIn("Respuesta final [1].", resultado.respuesta)
        self.assertIn("```mermaid", resultado.respuesta)

    def test_websocket_con_grafo_real_y_recuperacion_simulada(self):
        self.clasificar()
        with patch("app.agents.orquestador.graph.recuperar_chunks", return_value=[chunk()]) as buscar:
            with patch("app.service.Consulta.obtener_grafo", return_value=self.grafo):
                with TestClient(app) as cliente:
                    with cliente.websocket_connect("/chat/ws") as socket:
                        socket.send_json({"question": "Proceso", "area": "ventas"})
                        respuesta, eventos = self.recibir_respuesta(socket)
                        self.assertGreaterEqual(len(eventos), 5)
                        self.assertEqual(respuesta["type"], "answer")
                        self.assertEqual(respuesta["content"], "Respuesta final [1].")
                        self.assertEqual(respuesta["sources"][0]["source"], "manual.md")
                        socket.send_text("  ")
                        self.assertEqual(socket.receive_json()["type"], "error")
                        socket.send_text("Otra pregunta")
                        respuesta, _ = self.recibir_respuesta(socket)
                        self.assertEqual(respuesta["type"], "answer")
        self.assertEqual(buscar.call_args_list[0].kwargs["area"], "ventas")
        self.assertIsNone(buscar.call_args_list[1].kwargs["area"])

    def test_error_de_dependencia_no_cierra_websocket(self):
        self.clasificar()
        with patch(
            "app.agents.orquestador.graph.recuperar_chunks",
            side_effect=[EmbeddingsError("Ollama no disponible"), []],
        ):
            with patch("app.service.Consulta.obtener_grafo", return_value=self.grafo):
                with TestClient(app) as cliente:
                    with cliente.websocket_connect("/chat/ws") as socket:
                        socket.send_text("Pregunta")
                        respuesta, _ = self.recibir_respuesta(socket)
                        self.assertEqual(respuesta["message"], "Ollama no disponible")
                        socket.send_text("Otra pregunta")
                        respuesta, _ = self.recibir_respuesta(socket)
                        self.assertEqual(respuesta["content"], FALLBACK)

    def test_websocket_reanuda_sesion_y_valida_identificador(self):
        self.clasificar()
        with patch("app.agents.orquestador.graph.recuperar_chunks", return_value=[chunk()]) as buscar:
            with patch("app.service.Consulta.obtener_grafo", return_value=self.grafo):
                with TestClient(app) as cliente:
                    with cliente.websocket_connect("/chat/ws") as socket:
                        socket.send_json({"question": "Proceso", "session_id": "sesion-reconexion"})
                        self.assertEqual(self.recibir_respuesta(socket)[0]["type"], "answer")
                    self.clasificar(necesita_rag=False)
                    with cliente.websocket_connect("/chat/ws") as socket:
                        socket.send_json({"question": "Resume", "thread_id": "sesion-reconexion"})
                        self.assertEqual(self.recibir_respuesta(socket)[0]["type"], "answer")
                        socket.send_json({"question": "Pregunta", "session_id": []})
                        self.assertEqual(socket.receive_json()["type"], "error")
        buscar.assert_called_once()

    def test_stream_no_bloquea_event_loop(self):
        self.clasificar()
        entrada = Event()
        continuar = Event()

        def recuperar(*args, **kwargs):
            entrada.set()
            if not continuar.wait(timeout=5):
                raise AssertionError("La recuperación bloqueó el event loop")
            return [chunk()]

        async def ejecutar():
            async def liberar():
                while not entrada.is_set():
                    await asyncio.sleep(0.01)
                continuar.set()

            tarea = asyncio.create_task(liberar())
            eventos = [evento async for evento in consultar_stream("Pregunta", session_id="async")]
            await tarea
            return eventos
        with patch("app.agents.orquestador.graph.recuperar_chunks", side_effect=recuperar):
            with patch("app.service.Consulta.obtener_grafo", return_value=self.grafo):
                eventos = asyncio.run(ejecutar())
        self.assertEqual(eventos[0]["type"], "status")
        self.assertEqual(eventos[-1].respuesta, "Respuesta final [1].")

    def test_stream_serializa_turnos_concurrentes_de_la_misma_sesion(self):
        self.clasificar(necesita_rag=False)
        continuar = Event()

        def recuperar(*args, **kwargs):
            if not continuar.wait(timeout=5):
                raise AssertionError("No se liberó la recuperación")
            return [chunk()]

        async def consumir(pregunta):
            return [
                evento async for evento in
                consultar_stream(pregunta, session_id="concurrente")
            ]

        async def ejecutar():
            async def liberar():
                await asyncio.sleep(0.1)
                continuar.set()

            tarea = asyncio.create_task(liberar())
            respuestas = await asyncio.gather(consumir("Proceso"), consumir("Resume"))
            await tarea
            return respuestas

        with patch("app.agents.orquestador.graph.recuperar_chunks", side_effect=recuperar) as buscar:
            with patch("app.service.Consulta.obtener_grafo", return_value=self.grafo):
                respuestas = asyncio.run(ejecutar())
        buscar.assert_called_once()
        self.assertEqual(len(respuestas), 2)
        estado = self.grafo.get_state({"configurable": {"thread_id": "concurrente"}}).values
        self.assertEqual(len(estado["messages"]), 4)

    def test_cache_colecciones_evitar_consultas_repetidas(self):
        _colecciones_compatibles.cache_clear()
        self.addCleanup(_colecciones_compatibles.cache_clear)
        with patch("app.rag.retrieval.sufijo_coleccion", return_value="__modelo_3"):
            with patch("app.rag.retrieval.client.get_collections", return_value=SimpleNamespace(
                collections=[SimpleNamespace(name="ventas__modelo_3")]
            )) as listar:
                with patch("app.rag.retrieval._dimension_coleccion", return_value=3):
                    self.assertEqual(_colecciones_compatibles(3), ["ventas__modelo_3"])
                    self.assertEqual(_colecciones_compatibles(3), ["ventas__modelo_3"])
                    listar.assert_called_once()
                    _colecciones_compatibles.cache_clear()
                    _colecciones_compatibles(3)
                    self.assertEqual(listar.call_count, 2)

    def test_error_consultando_coleccion_por_area(self):
        with patch("app.rag.retrieval.embeber_consulta", return_value=[1.0]):
            with patch("app.rag.retrieval.client.collection_exists", side_effect=RuntimeError("Qdrant")):
                with self.assertRaises(RetrievalError):
                    recuperar_chunks("Pregunta", area="ventas")


if __name__ == "__main__":
    unittest.main()
