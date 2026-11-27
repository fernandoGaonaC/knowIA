import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_copilot import CopilotChatModel
from pydantic import Field

load_dotenv(Path(__file__).resolve().parents[2] / ".env")


class CopilotChatModelConToken(CopilotChatModel):
    """CopilotChatModel que autentica cada sesión con el token del usuario.

    langchain-copilot no expone ``github_token`` en su constructor, pero el
    SDK de Copilot sí lo acepta al crear la sesión. Así cada usuario usa su
    propia sesión de GitHub/Copilot sin compartir credenciales globales.
    """

    github_token: str | None = Field(default=None, exclude=True, repr=False)

    def _create_session_config(self, messages=None, **kwargs):
        config = super()._create_session_config(messages, **kwargs)
        if self.github_token:
            config["github_token"] = self.github_token
        return config


def _crear_llm(
    variable_tokens: str,
    tokens_por_defecto: int,
    token: str | None = None,
) -> CopilotChatModelConToken:
    return CopilotChatModelConToken(
        model_name=os.getenv("COPILOT_CHAT_MODEL", "gpt-4o"),
        temperature=float(os.getenv("COPILOT_TEMPERATURE", "0")),
        max_tokens=int(os.getenv(variable_tokens, str(tokens_por_defecto))),
        streaming=os.getenv("COPILOT_STREAMING", "false").lower() == "true",
        github_token=token,
    )


def obtener_llm(token: str | None = None) -> CopilotChatModelConToken:
    return _crear_llm("COPILOT_MAX_TOKENS", 1536, token)


def obtener_llm_disenador(token: str | None = None) -> CopilotChatModelConToken:
    return _crear_llm("COPILOT_MAX_TOKENS_DISENADOR", 512, token)
