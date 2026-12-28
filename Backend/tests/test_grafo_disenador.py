"""Prueba de extremo a extremo del nodo diseñador dentro del grafo.

No usa red ni token real: el modelo responde con un guion fijo según el
esquema que recibe en el mensaje de sistema.
"""

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app.agents.orquestador.graph import construir_grafo
from app.core.config_local import ChatGitHubCopilot

JSON_DIAGRAMA = (
    '{"tipo": "flowchart", "codigo_mermaid": '
    '"flowchart TD\\n  A[\\"Inicio\\"] --> B[\\"Fin\\"]"}'
)


class CopilotGuionizado(ChatGitHubCopilot):
    @property
    def _llm_type(self) -> str:
        return "copilot-guionizado"

    async def _responder(self, mensajes):
        sistema = "\n".join(
            str(mensaje.content)
            for mensaje in mensajes
            if isinstance(mensaje, SystemMessage)
        )
        if "TipoRespuesta" in sistema:
            return (
                '{"tipo_respuesta": "diagrama", "pide_diagrama": true, '
                '"es_proceso": true, "necesita_rag": false}'
            )
        if "DiagramaMermaid" in sistema:
            return JSON_DIAGRAMA
        return "Respuesta de prueba sobre el proceso de compras."


def test_grafo_genera_diagrama_con_el_disenador():
    grafo = construir_grafo(CopilotGuionizado(github_token="token-de-prueba"))
    estado = {
        "messages": [
            HumanMessage(content="¿Qué es el proceso de compras?"),
            AIMessage(content="El proceso de compras tiene varias etapas."),
            HumanMessage(content="Haz un diagrama del proceso de compras"),
        ],
        "area": None,
    }

    resultado = grafo.invoke(
        estado, config={"configurable": {"thread_id": "test-disenador"}}
    )

    assert resultado.get("necesita_rag") is False
    assert resultado.get("pide_diagrama") is True
    assert resultado["resultado_escritor"].startswith("Respuesta de prueba")
    assert resultado["resultado_diseñador"].startswith("```mermaid")
    assert 'A["Inicio"]' in resultado["resultado_diseñador"]
