"""Generación de respuestas de chat con el SDK oficial de GitHub Copilot.

Cada petición crea su propio ``CopilotClient`` y su propia sesión, aislados
por usuario. La recuperación documental sigue siendo la misma: embeddings
locales con Ollama y búsqueda en Qdrant mediante ``app.rag.retrieval``.
"""

from __future__ import annotations

import hashlib
import logging
import os
import tempfile
from pathlib import Path

try:
    from copilot import CopilotClient, PermissionHandler, RuntimeConnection, ToolSet
    from copilot.session_events import AssistantMessageData, SessionEvent
except ImportError as exc:  # pragma: no cover - error de entorno
    raise ImportError(
        "github-copilot-sdk>=1.0.35 es obligatorio para el chat con Copilot. "
        "El entorno actual tiene una versión anterior; ejecuta "
        "'pip install -r Backend/requirements.txt' con el Python del backend."
    ) from exc

from app.core.config_local import LLMSinSesionError
from app.agents.copilot_tool import NOMBRE_HERRAMIENTA_RAG, crear_herramienta_rag
from app.rag.llm.llm_client import (
    FALLBACK,
    GenerationError,
    RespuestaRAG,
    anotar_citas,
    construir_respuesta,
)
from app.rag.retrieval.retriever import ChunkRecuperado

logger = logging.getLogger(__name__)

DEFAULT_COPILOT_MODEL = "claude-sonnet-4.5"
DEFAULT_TIMEOUT = 120.0

SYSTEM_PROMPT = (
    "Eres knowIA, un asistente documental que responde siempre en español.\n"
    "REGLA OBLIGATORIA: antes de responder cualquier pregunta, debes invocar "
    f"la herramienta '{NOMBRE_HERRAMIENTA_RAG}' para consultar la base de "
    "conocimiento. No respondas de memoria ni con conocimiento externo.\n"
    "Usa únicamente los fragmentos devueltos por la herramienta.\n"
    "Cita cada afirmación con [1], [2], etc. según el fragmento usado.\n"
    "No inventes fuentes, índices, datos, responsables ni plazos.\n"
    f"Si la herramienta no devuelve información, responde exactamente: {FALLBACK}"
)


def modelo_copilot() -> str:
    """Modelo empresarial configurable para las sesiones de Copilot."""
    valor = (os.getenv("COPILOT_MODEL") or "").strip()
    return valor or DEFAULT_COPILOT_MODEL


def _timeout_copilot() -> float:
    try:
        return max(float(os.getenv("COPILOT_TIMEOUT", str(DEFAULT_TIMEOUT))), 1.0)
    except ValueError:
        return DEFAULT_TIMEOUT


def _directorio_base(token: str) -> str:
    """Devuelve un directorio de estado aislado por usuario.

    El nombre se deriva del hash del token para no persistir credenciales ni
    compartir sesiones entre cuentas.
    """
    raiz = (os.getenv("COPILOT_BASE_DIR") or "").strip()
    base = Path(raiz) if raiz else Path(tempfile.gettempdir()) / "knowia-copilot"
    huella = hashlib.sha256(token.encode("utf-8")).hexdigest()[:24]
    directorio = base / huella
    directorio.mkdir(parents=True, exist_ok=True)
    return str(directorio)


def _crear_cliente(token: str) -> CopilotClient:
    """Crea un cliente aislado para el usuario autenticado.

    Equivale al objeto de configuración aislado
    ``{"mode": "empty", "gitHubToken": token, "useLoggedInUser": False}``.
    En el SDK de Python esos campos son los argumentos ``mode``,
    ``github_token`` y ``use_logged_in_user``.
    """
    opciones: dict[str, object] = {
        "mode": "empty",
        "github_token": token,
        "use_logged_in_user": False,
        "base_directory": _directorio_base(token),
        "log_level": os.getenv("COPILOT_LOG_LEVEL", "error"),
    }
    ruta_cli = (os.getenv("COPILOT_CLI_PATH") or "").strip()
    if ruta_cli:
        opciones["connection"] = RuntimeConnection.for_stdio(path=ruta_cli)

    return CopilotClient(**opciones)  # type: ignore[arg-type]


def _prompt_usuario(pregunta: str, area: str | None) -> str:
    if area:
        return (
            f"Área documental preferida: {area}\n"
            f"Pregunta del usuario: {pregunta}\n\n"
            f"Recuerda invocar '{NOMBRE_HERRAMIENTA_RAG}' antes de responder."
        )
    return (
        f"Pregunta del usuario: {pregunta}\n\n"
        f"Recuerda invocar '{NOMBRE_HERRAMIENTA_RAG}' antes de responder."
    )


def _extraer_texto(evento: SessionEvent | None) -> str:
    if evento is None:
        return ""
    datos = getattr(evento, "data", None)
    if isinstance(datos, AssistantMessageData):
        return (datos.content or "").strip()
    contenido = getattr(datos, "content", "")
    return contenido.strip() if isinstance(contenido, str) else ""


async def consultar_copilot(
    pregunta: str,
    area: str | None = None,
    token: str | None = None,
) -> RespuestaRAG:
    """Responde una consulta usando una sesión de Copilot con la herramienta RAG.

    La herramienta se ejecuta dentro de la sesión del agente, de modo que el
    modelo decide cuándo consultar los documentos. Al final solo se adjuntan
    como fuentes los fragmentos que la respuesta cita.
    """
    if not token or not token.strip():
        raise LLMSinSesionError(
            "Inicia sesión con GitHub para usar el chat."
        )

    token = token.strip()
    pregunta = pregunta.strip()
    if not pregunta:
        return RespuestaRAG(respuesta=FALLBACK, fuentes=[])

    chunks: list[ChunkRecuperado] = []
    fallos: list[Exception] = []

    def recolectar(nuevos: list[ChunkRecuperado]) -> None:
        chunks.extend(nuevos)

    def registrar_fallo(exc: Exception) -> None:
        fallos.append(exc)

    herramienta = crear_herramienta_rag(
        token,
        area,
        al_recuperar=recolectar,
        al_fallar=registrar_fallo,
    )

    cliente = _crear_cliente(token)
    sesion = None
    try:
        await cliente.start()
        sesion = await cliente.create_session(
            model=modelo_copilot(),
            tools=[herramienta],
            available_tools=ToolSet().add_custom(NOMBRE_HERRAMIENTA_RAG),
            system_message={"mode": "append", "content": SYSTEM_PROMPT},
            working_directory=_directorio_base(token),
            streaming=False,
            on_permission_request=PermissionHandler.approve_all,
        )

        try:
            evento = await sesion.send_and_wait(
                _prompt_usuario(pregunta, area),
                timeout=_timeout_copilot(),
            )
        except TimeoutError as exc:
            raise GenerationError(
                "La generación con GitHub Copilot tardó demasiado. "
                "Intenta de nuevo o simplifica la consulta."
            ) from exc

        contenido = _extraer_texto(evento)
        if not contenido:
            if fallos:
                raise fallos[0]
            raise GenerationError(
                "GitHub Copilot no devolvió una respuesta para la consulta."
            )

        if chunks:
            contenido = anotar_citas(contenido, chunks)

        return construir_respuesta(contenido, chunks)
    except (LLMSinSesionError, GenerationError):
        raise
    except Exception as exc:  # noqa: BLE001 - dependencia externa
        logger.exception("Error generando la respuesta con GitHub Copilot")
        raise GenerationError(
            f"No se pudo generar la respuesta con GitHub Copilot: {exc}"
        ) from exc
    finally:
        if sesion is not None:
            try:
                await sesion.disconnect()
            except Exception:  # noqa: BLE001 - el cierre no debe ocultar el resultado
                logger.debug("No se pudo desconectar la sesión de Copilot", exc_info=True)
        try:
            await cliente.stop()
        except Exception:  # noqa: BLE001 - no ocultar el error original
            logger.debug("No se pudo detener el cliente de Copilot", exc_info=True)
