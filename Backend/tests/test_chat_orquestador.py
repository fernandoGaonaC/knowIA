import unittest
import asyncio
import os
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage

from app.agents.orquestador.graph import (
    _limpiar_mermaid, _mermaid_valido, construir_grafo,
)
from app.core.config_local import LLMSinSesionError, obtener_llm
from app.main import app
from app.rag.embeddings import (
    DEFAULT_BASE_URL,
    DEFAULT_MODEL,
    EmbeddingsError,
    obtener_embeddings,
)
from app.rag.generation import (
    FALLBACK, GenerationError, anotar_citas, construir_respuesta,
    extraer_etapas, quitar_referencias,
)
from app.rag.retrieval import (
    ChunkRecuperado, RetrievalError, _colecciones_compatibles,
    _expandir_documento_especifico, _seleccionar_diversos, recuperar_chunks,
)
from app.service.chunker import cortadorDocumento
from app.service.Consulta import consultar, consultar_stream


def chunk(
    fuente="manual.md", documento_id="doc", chunk_index=0, score=0.9,
    texto="El procedimiento requiere aprobación.",
):
    return ChunkRecuperado(
        texto=texto,
        fuente=fuente,
        area_id="ventas",
        documento_id=documento_id,
        chunk_index=chunk_index,
        score=score,
        coleccion="ventas__modelo_3",
    )


def agente(respuesta):
    return Mock(invoke=Mock(return_value={"messages": [AIMessage(content=respuesta)]}))


class ConfigLLMTests(unittest.TestCase):
    def test_llm_usa_copilot_con_token_de_sesion(self):
        with patch.dict(
            os.environ,
            {
                "COPILOT_CHAT_MODEL": "gpt-4o",
                "COPILOT_API_BASE": "https://api.githubcopilot.com",
                "LLM_STREAMING": "false",
            },
        ), patch(
            "app.core.config_local.token_copilot",
            return_value=("tid_copilot", "https://api.githubcopilot.com"),
        ) as canjear:
            llm = obtener_llm("gho_token_de_prueba")
            llm._refrescar_token()

        canjear.assert_called_with("gho_token_de_prueba")
        self.assertEqual(llm.model_name, "gpt-4o")
        self.assertEqual(llm.openai_api_base, "https://api.githubcopilot.com")
        self.assertEqual(llm.root_client.api_key, "tid_copilot")
        self.assertFalse(llm.streaming)

    def test_llm_sin_token_no_se_construye(self):
        with self.assertRaises(LLMSinSesionError):
            obtener_llm(None)

    def test_embeddings_usan_ollama_local(self):
        from app.rag import embeddings

        embeddings.obtener_embeddings.cache_clear()
        embeddings.obtener_modelo_embeddings.cache_clear()
        with patch.dict(
            os.environ,
            {
                "OLLAMA_EMBEDDINGS_MODEL": DEFAULT_MODEL,
                "OLLAMA_BASE_URL": DEFAULT_BASE_URL,
            },
        ), patch("app.rag.embeddings.OllamaEmbeddings") as crear_embeddings:
            modelo = obtener_embeddings()

        crear_embeddings.assert_called_once_with(
            model=DEFAULT_MODEL,
            base_url=DEFAULT_BASE_URL,
        )
        self.assertIs(modelo, crear_embeddings.return_value)


class ChatOrquestadorTests(unittest.TestCase):
    def setUp(self):
        self.llm = Mock()
        self.llm.invoke.return_value = AIMessage(content="consulta autónoma")
        self.clasificador = Mock()
        self.llm.with_structured_output.return_value = self.clasificador
        self.escritor = agente("Respuesta final [1].")
        self.disenador = Mock(
            invoke=Mock(return_value={
                "structured_response": SimpleNamespace(
                    codigo_mermaid='flowchart TD\n    A["Inicio"] --> B["Fin"]'
                )
            })
        )
        patches = [
            patch("app.service.metricas_consulta._guardar_registro"),
            patch("app.agents.orquestador.graph.agente_escritor", return_value=self.escritor),
            patch("app.agents.orquestador.graph.agente_disenador", return_value=self.disenador),
            patch("app.api.chat.token_desde_cookies", return_value="token-de-prueba"),
        ]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        self.grafo = construir_grafo(self.llm)

    def clasificar(self, tipo="simple", necesita_rag=True, es_proceso=False, pide_diagrama=None):
        self.clasificador.invoke.return_value = SimpleNamespace(
            tipo_respuesta=tipo,
            pide_diagrama=tipo == "diagrama" if pide_diagrama is None else pide_diagrama,
            necesita_rag=necesita_rag,
            es_proceso=es_proceso,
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
                self.disenador.invoke.reset_mock()
                with patch("app.agents.orquestador.graph.recuperar_chunks", return_value=[chunk()]) as buscar:
                    with patch("app.service.Consulta.obtener_grafo", return_value=self.grafo):
                        respuesta = consultar("¿Cuál es la política?", "ventas")
                buscar.assert_called_once_with("¿Cuál es la política?", area="ventas")
                self.assertEqual(respuesta.fuentes[0].fuente, "manual.md")
                self.escritor.invoke.assert_called_once()
                self.assertEqual(self.disenador.invoke.called, ruta == "diagrama")
                if ruta == "diagrama":
                    self.assertIn("Respuesta final [1].", respuesta.respuesta)
                    self.assertIn("```mermaid", respuesta.respuesta)
                else:
                    self.assertEqual(respuesta.respuesta, "Respuesta final [1].")

    def test_escritor_recibe_chunks_reales_y_no_parafrasis_de_otro_agente(self):
        self.clasificar()
        with patch("app.agents.orquestador.graph.recuperar_chunks", return_value=[chunk()]):
            with patch("app.service.Consulta.obtener_grafo", return_value=self.grafo):
                consultar("¿Cuál es el proceso?", "ventas")
        entrada = self.escritor.invoke.call_args.args[0]["messages"][0]["content"]
        self.assertIn("[1] Fuente: manual.md", entrada)
        self.assertIn(chunk().texto, entrada)
        self.assertNotIn("Diseño técnico", entrada)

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
                {"messages": [HumanMessage(content="Consulta")], "area": "ventas"},
                config=config, stream_mode="updates",
            ))
        consultor = next(update["consultor"] for update in updates if "consultor" in update)
        self.assertIn("CONTEXTO:", consultor["resultado_consultor"])
        self.assertIn(chunk().texto, consultor["resultado_consultor"])
        self.assertNotIn("messages", consultor)
        self.assertEqual(
            [next(iter(update)) for update in updates],
            ["clasificador", "condensar", "consultor", "escritor"],
        )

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
        self.assertFalse(estado["necesita_rag"])
        self.assertTrue(any(m.type == "ai" for m in estado["messages"]))
        self.assertTrue(all("```mermaid" not in m.content for m in estado["messages"]))
        self.assertIn("Respuesta final [1].", self.clasificador.invoke.call_args.args[0])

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

    def test_disenador_se_ejecuta_despues_del_escritor_y_usa_su_texto(self):
        self.clasificar("diagrama")
        orden = []

        def escribir(_):
            orden.append("escritor")
            return {"messages": [AIMessage(content="Texto [1].")]}

        def dibujar(_):
            orden.append("disenador")
            return {"structured_response": SimpleNamespace(
                codigo_mermaid='flowchart TD\n    A["Inicio"] --> B["Fin"]'
            )}

        self.escritor.invoke.side_effect = escribir
        self.disenador.invoke.side_effect = dibujar
        with patch("app.agents.orquestador.graph.recuperar_chunks", return_value=[chunk()]):
            with patch("app.service.Consulta.obtener_grafo", return_value=self.grafo):
                respuesta = consultar("Dibuja el proceso")
        self.assertEqual(orden, ["escritor", "disenador"])
        self.assertIn("Texto [1].", respuesta.respuesta)
        self.assertIn("```mermaid", respuesta.respuesta)
        entrada_disenador = self.disenador.invoke.call_args.args[0]["messages"][0]["content"]
        self.assertIn("Contenido:\nTexto.", entrada_disenador)
        self.assertNotIn("[1]", entrada_disenador)

    def test_pregunta_de_proceso_filtra_chunks_de_otras_areas(self):
        self.clasificar(es_proceso=True)
        self.escritor.invoke.return_value = {
            "messages": [AIMessage(content="Texto [1].")]
        }
        del_proceso = ChunkRecuperado(
            texto="El proceso de actas de entrega define las etapas.",
            fuente="proceso.md",
            area_id="proceso",
            documento_id="proceso",
            chunk_index=0,
            score=0.8,
            coleccion="proceso__modelo",
        )
        otra_area = chunk("instagram.md", "instagram", texto="Instagram reels y fotos.")
        with patch(
            "app.agents.orquestador.graph.recuperar_chunks",
            return_value=[del_proceso, otra_area],
        ):
            with patch("app.service.Consulta.obtener_grafo", return_value=self.grafo):
                consultar("Explícame el proceso de actas de entrega")
        entrada = self.escritor.invoke.call_args.args[0]["messages"][0]["content"]
        self.assertIn("proceso.md", entrada)
        self.assertNotIn("Instagram", entrada)

    def test_diagrama_de_proceso_se_construye_desde_etapas(self):
        self.clasificar("diagrama", es_proceso=True)
        self.escritor.invoke.return_value = {
            "messages": [AIMessage(content="Texto [1].")]
        }
        tabla = (
            "| N.º | Etapa | Duración | Entregable |\n"
            "| --- | --- | --- | --- |\n"
            "| 1 | Planificación | 5 días | Plan de versión |\n"
            "| 2 | Desarrollo | 15 días | Código congelado |\n"
            "| 3 | Pruebas (QA) | 7 días | Informe |\n"
        )
        with patch(
            "app.agents.orquestador.graph.recuperar_chunks",
            return_value=[chunk(texto=tabla)],
        ):
            with patch("app.service.Consulta.obtener_grafo", return_value=self.grafo):
                respuesta = consultar("Dibuja el proceso")
        self.assertFalse(self.disenador.invoke.called)
        self.assertIn('E1["Planificación"]', respuesta.respuesta)
        self.assertIn('E3["Pruebas (QA)"]', respuesta.respuesta)
        self.assertIn("E1 --> E2", respuesta.respuesta)

    def test_pregunta_de_proceso_genera_diagrama_sin_pedirlo(self):
        """Una consulta sobre un proceso debe incluir su flujo Mermaid."""
        self.clasificar("tecnica", es_proceso=True)
        self.escritor.invoke.return_value = {
            "messages": [AIMessage(content="Texto [1].")]
        }
        proceso = ChunkRecuperado(
            texto=(
                "1. Requerimiento\n\nEl área solicita el insumo.\n\n"
                "2. Validación Presupuestal\n\nFinanzas valida el saldo.\n\n"
                "3. Cotización\n\nCompras pide tres cotizaciones.\n\n"
                "4. Aprobación y Orden de Compra\n\nGerencia aprueba.\n\n"
                "5. Recepción y Cierre\n\nAlmacén recibe la mercancía."
            ),
            fuente="Acta_Proceso_Compras.md",
            area_id="proceso",
            documento_id="compras",
            chunk_index=0,
            score=0.9,
            coleccion="proceso__modelo_3",
        )
        with patch(
            "app.agents.orquestador.graph.recuperar_chunks",
            return_value=[proceso],
        ):
            with patch("app.service.Consulta.obtener_grafo", return_value=self.grafo):
                respuesta = consultar("¿Cuál es el proceso de compras?")
        # El flujo se construye desde las etapas, sin otra llamada al modelo.
        self.assertFalse(self.disenador.invoke.called)
        self.assertIn("```mermaid", respuesta.respuesta)
        self.assertIn('E1["Requerimiento"]', respuesta.respuesta)
        self.assertIn('E5["Recepción y Cierre"]', respuesta.respuesta)
        self.assertIn("E1 --> E2", respuesta.respuesta)

    def test_detecta_proceso_aunque_el_clasificador_no_lo_marque(self):
        """Si el LLM no marca es_proceso, la pregunta con "proceso" lo activa."""
        self.clasificar("simple", es_proceso=False)
        self.escritor.invoke.return_value = {
            "messages": [AIMessage(content="Texto [1].")]
        }
        proceso = ChunkRecuperado(
            texto=(
                "1. Recepción y Radicación\n\nSe recibe la solicitud.\n\n"
                "2. Clasificación y Escalamiento\n\nSe categoriza la urgencia.\n\n"
                "3. Análisis y Resolución\n\nSe investiga la causa."
            ),
            fuente="Acta_Proceso_PQRS.md",
            area_id="proceso",
            documento_id="pqrs",
            chunk_index=0,
            score=0.9,
            coleccion="proceso__modelo_3",
        )
        with patch(
            "app.agents.orquestador.graph.recuperar_chunks",
            return_value=[proceso],
        ):
            with patch("app.service.Consulta.obtener_grafo", return_value=self.grafo):
                respuesta = consultar("¿Cuál es el proceso de PQRS?")
        self.assertIn("```mermaid", respuesta.respuesta)
        self.assertIn('E1["Recepción y Radicación"]', respuesta.respuesta)

    def test_extraer_etapas_de_lista_numerada_de_proceso(self):
        texto = (
            "1. Requerimiento\n\nEl área solicita.\n\n"
            "2. Validación Presupuestal\n\nFinanzas valida.\n\n"
            "3. Cotización\n\nCompras cotiza.\n"
        )
        self.assertEqual(extraer_etapas([chunk(texto=texto)]), "")
        proceso = ChunkRecuperado(
            texto=texto,
            fuente="Acta_Proceso_Compras.md",
            area_id="proceso",
            documento_id="compras",
            chunk_index=0,
            score=0.9,
            coleccion="proceso__modelo_3",
        )
        etapas = extraer_etapas([proceso])
        self.assertIn("1. Requerimiento", etapas)
        self.assertIn("3. Cotización", etapas)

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

    def test_diagrama_desde_historial_salta_rag(self):
        self.clasificar()
        with patch("app.agents.orquestador.graph.recuperar_chunks", return_value=[chunk()]) as buscar:
            with patch("app.service.Consulta.obtener_grafo", return_value=self.grafo):
                consultar("Proceso", session_id="diagrama-historial")
                self.clasificar("diagrama", necesita_rag=False)
                resultado = consultar("Dibuja lo anterior", session_id="diagrama-historial")
        buscar.assert_called_once()
        self.assertIn("Respuesta final [1].", resultado.respuesta)
        self.assertIn("```mermaid", resultado.respuesta)

    def test_citas_verificadas(self):
        self.assertEqual(construir_respuesta("Respuesta sin citas.", [chunk()]).fuentes, [])
        respuesta = construir_respuesta("Dato inventado [9].", [chunk()])
        self.assertEqual(respuesta.respuesta, FALLBACK)
        self.assertEqual(respuesta.fuentes, [])
        citada = construir_respuesta("Dato [1].", [chunk(), chunk("otra.md", "otro")])
        self.assertEqual([fuente.fuente for fuente in citada.fuentes], ["manual.md"])

    def test_recuperacion_limita_chunks_por_documento(self):
        resultados = [
            chunk("a.md", "a", 0, 0.9),
            chunk("a.md", "a", 1, 0.8),
            chunk("a.md", "a", 2, 0.7),
            chunk("b.md", "b", 0, 0.6),
            chunk("b.md", "b", 1, 0.5),
            chunk("b.md", "b", 2, 0.4),
            chunk("c.md", "c", 0, 0.3),
        ]
        seleccion = _seleccionar_diversos(resultados, top_k=5, max_por_documento=2)
        self.assertEqual(len(seleccion), 5)
        self.assertEqual(len([c for c in seleccion if c.documento_id == "a"]), 2)
        self.assertEqual(len([c for c in seleccion if c.documento_id == "b"]), 2)

    def test_mermaid_invalido_o_con_nombres_internos_se_descarta(self):
        self.assertFalse(_mermaid_valido('flowchart TD\n    A["Inicio"] -->'))
        self.assertFalse(_mermaid_valido('flowchart TD\n    A["Orquestador"] --> B["Fin"]'))
        self.assertFalse(_mermaid_valido("texto plano"))
        self.assertFalse(_mermaid_valido("flowchart TD\n    [1] Acta.pdf"))
        self.assertFalse(_mermaid_valido("flowchart TD\n    A[Pruebas (QA)] --> B[Fin]"))
        self.assertTrue(_mermaid_valido('flowchart TD\n    A["Inicio"] --> B["Fin"]'))

    def test_mermaid_limpia_referencias_y_cita_etiquetas(self):
        codigo = """```mermaid
flowchart TD
    A[Inicio] --> B[Pruebas (QA)]
**Referencias**
* [1] Acta.pdf
```"""
        limpio = _limpiar_mermaid(codigo)
        self.assertNotIn("[1]", limpio)
        self.assertNotIn("```", limpio)
        self.assertIn('B["Pruebas (QA)"]', limpio)
        self.assertTrue(_mermaid_valido(limpio))

    def test_respuesta_sin_bloque_de_referencias_redundante(self):
        texto = (
            "Contenido [1].\n\n**Referencias**\n---------------\n\n"
            "*   [1] manual.md\n\n```mermaid\nflowchart TD\n```"
        )
        limpio = quitar_referencias(texto)
        self.assertNotIn("Referencias", limpio)
        self.assertIn("```mermaid", limpio)

    def test_anotar_citas_por_coincidencia_con_chunks(self):
        texto = (
            "El procedimiento requiere aprobación.\n\n"
            "**Título**\n\n"
            "Sin coincidencia alguna."
        )
        anotado = anotar_citas(texto, [chunk()])
        self.assertIn("aprobación. [1]", anotado)
        self.assertIn("Sin coincidencia alguna.", anotado)
        self.assertNotIn("Sin coincidencia alguna. [", anotado)

    def test_anotar_citas_descarta_cita_sin_respaldo(self):
        chunks = [
            chunk(
                "proceso.md",
                "proceso",
                texto=(
                    "La planificación define el alcance y dura 5 días. "
                    "El plan de versión se elabora en planificación."
                ),
            ),
            chunk(
                "instagram.md",
                "instagram",
                texto="Instagram es una red social para compartir fotos y reels.",
            ),
        ]
        texto = (
            "La planificación dura 5 días [1].\n"
            "La planificación y el plan de versión aparecen en el Acta de "
            "Entrega [2]."
        )
        anotado = anotar_citas(texto, chunks)
        self.assertIn("[1]", anotado.splitlines()[0])
        self.assertNotIn("[2]", anotado)

    def test_no_expone_etiquetas_internas_del_prompt(self):
        self.clasificar()
        self.escritor.invoke.return_value = {
            "messages": [AIMessage(
                content="Texto [1].\n**Nota:** La lista ETAPAS DETECTADAS se usó."
            )]
        }
        with patch("app.agents.orquestador.graph.recuperar_chunks", return_value=[chunk()]):
            with patch("app.service.Consulta.obtener_grafo", return_value=self.grafo):
                respuesta = consultar("Pregunta")
        self.assertIn("Texto [1].", respuesta.respuesta)
        self.assertNotIn("ETAPAS DETECTADAS", respuesta.respuesta)

    def test_no_repite_lista_auxiliar_de_etapas(self):
        self.clasificar(es_proceso=True)
        self.escritor.invoke.return_value = {
            "messages": [AIMessage(content=(
                "1. **Planificación** [1]: Definir alcance.\n"
                "2. **Desarrollo** [2]: Construir.\n\n"
                "1. Planificación — 5 días — Plan de versión [1]\n"
                "2. Desarrollo — 15 días — Código congelado [2]\n\n"
                "Ambas listas coinciden en las etapas del proceso. [1]"
            ))]
        }
        with patch(
            "app.agents.orquestador.graph.recuperar_chunks",
            return_value=[chunk(), chunk("otra.md", "otro")],
        ):
            with patch("app.service.Consulta.obtener_grafo", return_value=self.grafo):
                respuesta = consultar("Pregunta")
        self.assertIn("**Planificación**", respuesta.respuesta)
        self.assertNotIn("— 5 días —", respuesta.respuesta)
        self.assertNotIn("Ambas listas", respuesta.respuesta)

    def test_extraer_etapas_de_tabla_ruidosa(self):
        texto = """
| 1 Planificación |     |     | Producto | 5 días Plan de versión |
| 2 Desarrollo |     |     | Ingeniería | 15 días Código congelado |
| 3 Pruebas (QA) |     |     | Calidad | 7 días Informe de pruebas |
| Despliegue | Publicar en oleadas |     |     |     |
| 5 |     |     | Operaciones | 10 días Registro de despliegue |
| 6 Monitoreo |     |     | Analítica | 7 días Informe posterior |
"""
        etapas = extraer_etapas([chunk(texto=texto)])
        self.assertIn("1. Planificación — 5 días — Plan de versión", etapas)
        self.assertIn("5. Despliegue — 10 días — Registro de despliegue", etapas)
        self.assertIn("6. Monitoreo — 7 días — Informe posterior", etapas)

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
            side_effect=[EmbeddingsError("GitHub no disponible"), []],
        ):
            with patch("app.service.Consulta.obtener_grafo", return_value=self.grafo):
                with TestClient(app) as cliente:
                    with cliente.websocket_connect("/chat/ws") as socket:
                        socket.send_text("Pregunta")
                        respuesta, _ = self.recibir_respuesta(socket)
                        self.assertEqual(respuesta["message"], "GitHub no disponible")
                        socket.send_text("Otra pregunta")
                        respuesta, _ = self.recibir_respuesta(socket)
                        self.assertEqual(respuesta["content"], FALLBACK)

    def test_websocket_no_reanuda_sesion_ajena_y_valida_identificador(self):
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
        self.assertEqual(buscar.call_count, 2)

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

    def test_timeout_de_nodo_devuelve_error_controlado(self):
        class GrafoLento:
            async def astream(self, *args, **kwargs):
                await asyncio.sleep(2)
                yield {}

        async def ejecutar():
            with patch.dict(os.environ, {"RAG_NODE_TIMEOUT": "1"}):
                with patch(
                    "app.service.Consulta.obtener_grafo",
                    return_value=GrafoLento(),
                ):
                    with self.assertRaises(GenerationError):
                        async for _ in consultar_stream(
                            "Pregunta", session_id="timeout"
                        ):
                            pass

        asyncio.run(ejecutar())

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
                    recuperar_chunks("Pregunta", area="ventas", token="token")

    def test_chunker_reconstruye_tablas_partidas_y_conserva_lista_novedades_completa(self):
        texto_spotify = Path(
            __file__
        ).resolve().parents[1] / "documentos" / "actas" / "Acta_02_Spotify_v9.1.0__0fd766a3.md"
        chunks = cortadorDocumento(texto_spotify.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(chunks), 3)
        # El chunk 0 debe tener prefijo contextual y las 5 novedades completas sin cortar la novedad 4 o 5
        self.assertIn("[Acta N.º 002-2026 | Aplicación: Spotify | Versión: v9.1.0", chunks[0])
        self.assertIn("1 Mezcla diaria con recomendaciones por estado de ánimo", chunks[0])
        self.assertIn("4 Ecualizador adaptativo", chunks[0])
        self.assertIn("5 Widget para pantalla de bloqueo", chunks[0])
        # El comentario de Laura Cifuentes partido en 3 líneas queda unido en una sola línea
        self.assertIn(
            "Laura Cifuentes (Operaciones): Solicita un plan de contingencia",
            chunks[1],
        )

    def test_expansion_documento_especifico_recupera_todas_las_secciones_de_la_app(self):
        resultados = [
            chunk("Acta_01_WhatsApp_v2.26.14.pdf", "doc-wa", 0, 0.82, "Aplicación: WhatsApp"),
            chunk("Acta_02_Spotify_v9.1.0.pdf", "doc-sp", 0, 0.75, "Aplicación: Spotify"),
            chunk("Acta_03_Instagram_v315.0.pdf", "doc-ig", 0, 0.73, "Aplicación: Instagram"),
        ]
        puntos_wa = [
            SimpleNamespace(payload={
                "texto": "Aplicación: WhatsApp\n2. Lista de novedades\n5 Nuevo editor de stickers Multimedia Baja Pendiente",
                "fuente": "Acta_01_WhatsApp_v2.26.14.pdf",
                "area_id": "docs",
                "documento_id": "doc-wa",
                "chunk_index": 0,
            }),
            SimpleNamespace(payload={
                "texto": "4. Integrantes del equipo\nEsteban Lozano Peña Analista de Seguridad Seguridad Ausente",
                "fuente": "Acta_01_WhatsApp_v2.26.14.pdf",
                "area_id": "docs",
                "documento_id": "doc-wa",
                "chunk_index": 1,
            }),
            SimpleNamespace(payload={
                "texto": "6. Firmas de conformidad\nCamila Restrepo Ortiz Andrés Felipe Mora",
                "fuente": "Acta_01_WhatsApp_v2.26.14.pdf",
                "area_id": "docs",
                "documento_id": "doc-wa",
                "chunk_index": 2,
            }),
        ]
        with patch("app.rag.retrieval.listar_chunks_documento", return_value=puntos_wa):
            seleccion = _expandir_documento_especifico(
                "Según el Acta 01 de WhatsApp, ¿cuáles son las 5 novedades y quién estuvo ausente?",
                resultados,
                top_k=5,
            )
        self.assertIsNotNone(seleccion)
        self.assertEqual([c.chunk_index for c in seleccion], [0, 1, 2])
        self.assertTrue(all(c.documento_id == "doc-wa" for c in seleccion))

    def test_anotar_citas_conserva_filas_de_tabla_y_elimina_citas_en_negaciones(self):
        chunks = [
            chunk(
                "Acta_01_WhatsApp_v2.26.14.pdf",
                "doc-wa",
                0,
                0.9,
                texto=(
                    "1 Bloqueo de chats con huella y rostro Seguridad Alta Completado\n"
                    "5 Nuevo editor de stickers Multimedia Baja Pendiente"
                ),
            ),
            chunk(
                "Acta_06_Proceso_Gestion_de_Actualizaciones.pdf",
                "doc-proc",
                0,
                0.7,
                texto="Proceso: Gestión de actualizaciones de aplicaciones móviles",
            ),
        ]
        respuesta_llm = (
            "| N.º | Novedad | Módulo | Prioridad | Estado |\n"
            "| --- | --- | --- | --- | --- |\n"
            "| 1 | Bloqueo de chats con huella y rostro | Seguridad | Alta | Completado |\n"
            "* [1]\n"
            "No se encontró información sobre la entrega de actualizaciones de aplicaciones móviles. [2]"
        )
        anotado = anotar_citas(respuesta_llm, chunks)
        self.assertIn("| 1 | Bloqueo de chats con huella y rostro | Seguridad | Alta | Completado [1] |", anotado)
        self.assertNotIn("* [1]", anotado)
        self.assertNotIn("[2]", anotado)


if __name__ == "__main__":
    unittest.main()
