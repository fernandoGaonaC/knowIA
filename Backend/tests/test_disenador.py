"""Pruebas del agente diseñador y de su integración con el grafo.

Se ejecutan sin red ni token real: se sustituye ``_responder`` del modelo
``ChatGitHubCopilot`` por una respuesta fija, de modo que se ejercita la ruta
real de ``with_structured_output``.
"""

import pytest

from app.agents.Diseñador.agent import DiagramaMermaid, fabricar_agente_disenador
from app.agents.orquestador.graph import _generar_codigo_diagrama
from app.core.config_local import ChatGitHubCopilot, LLMError

JSON_VALIDO = (
    '{"tipo": "flowchart", "codigo_mermaid": '
    '"flowchart TD\\n  A[\\"Inicio\\"] --> B[\\"Fin\\"]"}'
)

CODIGO_VALIDO = 'flowchart TD\n  A["Inicio"] --> B["Fin"]'


class CopilotFalso(ChatGitHubCopilot):
    """Modelo real con la llamada al SDK sustituida por una respuesta fija."""

    respuesta: str = ""

    @property
    def _llm_type(self) -> str:
        return "copilot-falso"

    async def _responder(self, mensajes):
        return self.respuesta


class CopilotSinBindTools(CopilotFalso):
    def bind_tools(self, *args, **kwargs):  # pragma: no cover - debe no llamarse
        raise AssertionError("El diseñador no debe usar bind_tools")


class DisenadorFalso:
    def __init__(self, resultado=None, error=None):
        self.resultado = resultado
        self.error = error
        self.entradas = []

    def invoke(self, entrada):
        self.entradas.append(entrada)
        if self.error is not None:
            raise self.error
        return self.resultado


def _llm(respuesta: str, clase=CopilotFalso):
    return clase(github_token="token-de-prueba", respuesta=respuesta)


def test_disenador_devuelve_diagrama_estructurado():
    agente = fabricar_agente_disenador(_llm(JSON_VALIDO))

    resultado = agente.invoke(
        {"messages": [{"role": "user", "content": "Diagrama del proceso"}]}
    )

    assert isinstance(resultado, DiagramaMermaid)
    assert resultado.tipo == "flowchart"
    assert resultado.codigo_mermaid.startswith("flowchart TD")


def test_disenador_no_usa_tool_calling():
    agente = fabricar_agente_disenador(
        _llm(JSON_VALIDO, clase=CopilotSinBindTools)
    )

    assert isinstance(agente.invoke("Diagrama del proceso"), DiagramaMermaid)


def test_disenador_acepta_entrada_de_texto():
    agente = fabricar_agente_disenador(_llm(JSON_VALIDO))

    resultado = agente.invoke("Diagrama del proceso")

    assert isinstance(resultado, DiagramaMermaid)


def test_disenador_falla_controladamente_con_json_invalido():
    agente = fabricar_agente_disenador(_llm("esto no es un JSON"))

    with pytest.raises(LLMError):
        agente.invoke("Diagrama del proceso")


def test_cadena_completa_produce_diagrama():
    agente = fabricar_agente_disenador(_llm(JSON_VALIDO))

    codigo = _generar_codigo_diagrama(agente, "contenido del proceso")

    assert codigo.startswith("flowchart TD")
    assert 'A["Inicio"]' in codigo


def test_nodo_acepta_resultado_dict():
    codigo = _generar_codigo_diagrama(
        DisenadorFalso({"codigo_mermaid": CODIGO_VALIDO}),
        "contenido",
    )

    assert codigo == CODIGO_VALIDO


def test_nodo_degrada_si_el_modelo_falla():
    codigo = _generar_codigo_diagrama(
        DisenadorFalso(error=RuntimeError("timeout del proveedor")),
        "contenido",
    )

    assert codigo == ""


def test_nodo_descarta_mermaid_invalido():
    codigo = _generar_codigo_diagrama(
        DisenadorFalso(DiagramaMermaid(tipo="flowchart", codigo_mermaid="no es mermaid")),
        "contenido",
    )

    assert codigo == ""


def test_nodo_descarta_nombres_internos():
    codigo = _generar_codigo_diagrama(
        DisenadorFalso(
            DiagramaMermaid(
                tipo="flowchart",
                codigo_mermaid='flowchart TD\n  A["Escritor"] --> B["Fin"]',
            )
        ),
        "contenido",
    )

    assert codigo == ""
