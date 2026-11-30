import logging
import os
import threading
import time
from pathlib import Path

import httpx2
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    PermissionDeniedError,
    RateLimitError,
)
from pydantic import Field

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "gpt-4o"
DEFAULT_TOKEN_URL = "https://api.github.com/copilot_internal/v2/token"
DEFAULT_API_BASE = "https://api.githubcopilot.com"

# Cabeceras que exige la pasarela de Copilot para identificar al cliente.
# Sin ellas la sesión queda restringida y algunas peticiones devuelven 400.
CABECERAS_COPILOT = {
    "Copilot-Integration-Id": "vscode-chat",
    "Editor-Version": "vscode/1.98.0",
    "Editor-Plugin-Version": "copilot-chat/0.23.2",
    "User-Agent": "GitHubCopilotChat/0.23.2",
    "X-GitHub-Api-Version": "2022-11-28",
}

# Margen para renovar el token de Copilot antes de que caduque.
_MARGEN_RENOVACION = 300

_cache_tokens: dict[str, tuple[str, float, str]] = {}
_cache_lock = threading.Lock()


class LLMError(RuntimeError):
    """Error controlado de la capa de generación."""


class LLMConnectionError(LLMError):
    """No se pudo conectar con GitHub para canjear el token o generar."""


class LLMSinSesionError(LLMError):
    """El token de GitHub no es válido o la cuenta no tiene Copilot."""


def _env(nuevo: str, viejo: str | None = None, default: str = "") -> str:
    """Lee una variable nueva y, si no existe, su equivalente antiguo."""
    valor = os.getenv(nuevo)
    if valor is None and viejo:
        valor = os.getenv(viejo)
    return (valor if valor is not None else default).strip() or default


def _int_env(nuevo: str, viejo: str | None, default: int) -> int:
    try:
        return int(_env(nuevo, viejo, str(default)))
    except ValueError:
        return default


def _float_env(nuevo: str, viejo: str | None, default: float) -> float:
    try:
        return float(_env(nuevo, viejo, str(default)))
    except ValueError:
        return default


def _bool_env(nuevo: str, viejo: str | None, default: bool = False) -> bool:
    valor = _env(nuevo, viejo, "true" if default else "false")
    return valor.lower() == "true"


def _token_url() -> str:
    return _env("COPILOT_TOKEN_URL", "GITHUB_COPILOT_TOKEN_URL", DEFAULT_TOKEN_URL)


def _api_base() -> str:
    return _env("COPILOT_API_BASE", None, DEFAULT_API_BASE).rstrip("/")


def _mensaje_conexion() -> str:
    return (
        f"No se pudo conectar con GitHub Copilot en '{_api_base()}'. "
        "Verifica la conexión a internet y que la cuenta tenga una "
        "suscripción activa a Copilot."
    )


def _traducir_error(exc: Exception) -> Exception:
    """Convierte errores del SDK de OpenAI en errores de dominio claros."""
    if isinstance(exc, (APIConnectionError, APITimeoutError)):
        logger.error(_mensaje_conexion())
        return LLMConnectionError(_mensaje_conexion())
    if isinstance(exc, (AuthenticationError, PermissionDeniedError)):
        logger.error("GitHub Copilot rechazó el token de sesión.")
        return LLMSinSesionError(
            "El token de GitHub caducó o la cuenta no tiene acceso a Copilot. "
            "Inicia sesión nuevamente."
        )
    if isinstance(exc, RateLimitError):
        logger.error("GitHub Copilot limitó las solicitudes.")
        return LLMError(
            "GitHub Copilot limitó las solicitudes. Intenta de nuevo en unos minutos."
        )
    if isinstance(exc, APIStatusError):
        detalle = getattr(exc, "message", None) or str(exc)
        logger.error("Copilot respondió %s: %s", exc.status_code, detalle)
        return LLMError(
            f"GitHub Copilot rechazó la solicitud ({exc.status_code}): {detalle}"
        )
    return exc


def _leer_token(respuesta: httpx2.Response) -> tuple[str, float, str]:
    if respuesta.status_code in (401, 403, 404):
        raise LLMSinSesionError(
            "GitHub rechazó el token de sesión o la cuenta no tiene Copilot. "
            "Inicia sesión nuevamente."
        )
    try:
        respuesta.raise_for_status()
    except httpx2.HTTPError as exc:
        raise LLMError(
            f"GitHub no pudo canjear el token de Copilot "
            f"({respuesta.status_code}): {respuesta.text[:200]}"
        ) from exc

    datos = respuesta.json()
    token = datos.get("token")
    if not token:
        raise LLMError("GitHub no devolvió un token de Copilot.")

    expira = float(datos.get("expires_at") or (time.time() + 1500))
    endpoints = datos.get("endpoints") or {}
    api = (endpoints.get("api") or _api_base()).rstrip("/")
    return str(token), expira, api


def _canjear_token(token: str) -> tuple[str, float, str]:
    cabeceras = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    try:
        with httpx2.Client(timeout=30.0) as cliente:
            respuesta = cliente.get(_token_url(), headers=cabeceras)
    except Exception as exc:  # noqa: BLE001 - se traduce a un error de dominio
        logger.error("No se pudo canjear el token de Copilot: %s", exc)
        raise LLMConnectionError(
            "No se pudo contactar con GitHub para obtener el token de Copilot. "
            "Verifica la conexión a internet."
        ) from exc
    return _leer_token(respuesta)


async def _canjear_token_async(token: str) -> tuple[str, float, str]:
    cabeceras = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    try:
        async with httpx2.AsyncClient(timeout=30.0) as cliente:
            respuesta = await cliente.get(_token_url(), headers=cabeceras)
    except Exception as exc:  # noqa: BLE001 - se traduce a un error de dominio
        logger.error("No se pudo canjear el token de Copilot: %s", exc)
        raise LLMConnectionError(
            "No se pudo contactar con GitHub para obtener el token de Copilot. "
            "Verifica la conexión a internet."
        ) from exc
    return _leer_token(respuesta)


def _vigente(guardado: tuple[str, float, str] | None) -> bool:
    return bool(guardado) and guardado[1] - _MARGEN_RENOVACION > time.time()


def token_copilot(token_github: str) -> tuple[str, str]:
    """Devuelve (token de Copilot, base de la API) para un token de GitHub.

    El token de Copilot dura unos 30 minutos, así que se reutiliza mientras
    siga vigente. La caché es por token de usuario, nunca compartida.
    """
    with _cache_lock:
        guardado = _cache_tokens.get(token_github)
    if _vigente(guardado):
        return guardado[0], guardado[2]

    nuevo, expira, api = _canjear_token(token_github)
    with _cache_lock:
        _cache_tokens[token_github] = (nuevo, expira, api)
    return nuevo, api


async def token_copilot_async(token_github: str) -> tuple[str, str]:
    with _cache_lock:
        guardado = _cache_tokens.get(token_github)
    if _vigente(guardado):
        return guardado[0], guardado[2]

    nuevo, expira, api = await _canjear_token_async(token_github)
    with _cache_lock:
        _cache_tokens[token_github] = (nuevo, expira, api)
    return nuevo, api


def _limpiar_cache() -> None:
    """Vacía la caché de tokens (usado por los tests)."""
    with _cache_lock:
        _cache_tokens.clear()


class ChatGitHubCopilot(ChatOpenAI):
    """ChatOpenAI contra la pasarela de Copilot con el token de cada usuario.

    ``langchain_openai`` no permite un ``api_key`` dinámico, así que antes de
    cada llamada se canjea (o reutiliza) el token de Copilot del usuario y se
    inyecta en el cliente HTTP. La caché es por token de GitHub, por lo que
    nunca se comparten credenciales entre usuarios.
    """

    github_token: str = Field(exclude=True, repr=False)

    def _actualizar_credenciales(self, token: str, api: str) -> None:
        for cliente in (self.root_client, self.root_async_client):
            if cliente is None:
                continue
            cliente.api_key = token
            if str(cliente.base_url).rstrip("/") != api:
                cliente.base_url = httpx2.URL(f"{api}/")

    def _refrescar_token(self) -> None:
        token, api = token_copilot(self.github_token)
        self._actualizar_credenciales(token, api)

    async def _refrescar_token_async(self) -> None:
        token, api = await token_copilot_async(self.github_token)
        self._actualizar_credenciales(token, api)

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self._refrescar_token()
        try:
            return super()._generate(
                messages,
                stop=stop,
                run_manager=run_manager,
                **kwargs,
            )
        except Exception as exc:  # noqa: BLE001 - se traduce a un error de dominio
            traducido = _traducir_error(exc)
            if traducido is exc:
                raise
            raise traducido from exc

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs):
        await self._refrescar_token_async()
        try:
            return await super()._agenerate(
                messages,
                stop=stop,
                run_manager=run_manager,
                **kwargs,
            )
        except Exception as exc:  # noqa: BLE001 - se traduce a un error de dominio
            traducido = _traducir_error(exc)
            if traducido is exc:
                raise
            raise traducido from exc

    def _stream(self, messages, stop=None, run_manager=None, **kwargs):
        self._refrescar_token()
        try:
            yield from super()._stream(
                messages,
                stop=stop,
                run_manager=run_manager,
                **kwargs,
            )
        except Exception as exc:  # noqa: BLE001 - se traduce a un error de dominio
            traducido = _traducir_error(exc)
            if traducido is exc:
                raise
            raise traducido from exc

    async def _astream(self, messages, stop=None, run_manager=None, **kwargs):
        await self._refrescar_token_async()
        try:
            async for chunk in super()._astream(
                messages,
                stop=stop,
                run_manager=run_manager,
                **kwargs,
            ):
                yield chunk
        except Exception as exc:  # noqa: BLE001 - se traduce a un error de dominio
            traducido = _traducir_error(exc)
            if traducido is exc:
                raise
            raise traducido from exc


def _crear_llm(
    variable_tokens: str,
    variable_tokens_legacy: str,
    tokens_por_defecto: int,
    token: str | None = None,
) -> ChatGitHubCopilot:
    if not token or not token.strip():
        raise LLMSinSesionError("Inicia sesión con GitHub para usar el chat.")

    return ChatGitHubCopilot(
        model=_env("COPILOT_CHAT_MODEL", "COPILOT_MODEL", DEFAULT_MODEL),
        temperature=_float_env("LLM_TEMPERATURE", "COPILOT_TEMPERATURE", 0.0),
        max_tokens=_int_env(
            variable_tokens,
            variable_tokens_legacy,
            tokens_por_defecto,
        ),
        streaming=_bool_env("LLM_STREAMING", "COPILOT_STREAMING", False),
        base_url=_api_base(),
        # Se sustituye por el token de Copilot en cada llamada.
        api_key="copilot-session-token",
        default_headers=CABECERAS_COPILOT,
        request_timeout=_float_env("LLM_TIMEOUT", None, 120.0),
        max_retries=0,
        stream_usage=False,
        github_token=token.strip(),
    )


def obtener_llm(token: str | None = None) -> ChatGitHubCopilot:
    return _crear_llm(
        "LLM_MAX_TOKENS",
        "COPILOT_MAX_TOKENS",
        1536,
        token,
    )


def obtener_llm_disenador(token: str | None = None) -> ChatGitHubCopilot:
    return _crear_llm(
        "LLM_MAX_TOKENS_DISENADOR",
        "COPILOT_MAX_TOKENS_DISENADOR",
        512,
        token,
    )
