
import asyncio
import hashlib
import json
import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator, Coroutine, List, Optional
from dotenv import load_dotenv
from langchain_core.callbacks import (AsyncCallbackManagerForLLMRun,CallbackManagerForLLMRun)
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import (AIMessage,AIMessageChunk,BaseMessage,HumanMessage,SystemMessage)
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from langchain_core.runnables import RunnableLambda
from pydantic import BaseModel, Field, ValidationError

from copilot import CopilotClient

try:  # SDK: la ruta del import cambió entre versiones
    from copilot.session import PermissionHandler
except ImportError:  # pragma: no cover
    from copilot import PermissionHandler

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "auto"
_EVENTOS_DELTA = {"assistant.message_delta", "assistant.message.delta"}

class LLMError(RuntimeError):
    """Error controlado de la capa de generación."""

class LLMConnectionError(LLMError):
    """No se pudo conectar con GitHub Copilot."""

class LLMSinSesionError(LLMError):
    """El token de GitHub no es válido o la cuenta no tiene Copilot."""

# ---------------------------------------------------------------------------
# Configuración
# ---------------------------------------------------------------------------
def _env(nuevo: str, viejo: str | None = None, default: str = "") -> str:
    """Lee una variable nueva y, si no existe, su equivalente antiguo."""
    valor = os.getenv(nuevo)
    if valor is None and viejo:
        valor = os.getenv(viejo)
    return (valor if valor is not None else default).strip() or default


def _float_env(nuevo: str, viejo: str | None, default: float) -> float:
    try:
        return float(_env(nuevo, viejo, str(default)))
    except ValueError:
        return default

_PISTAS_SESION = (
    "401",
    "403",
    "unauthorized",
    "forbidden",
    "not authenticated",
    "authentication",
    "bad credentials",
    "no copilot",
    "copilot subscription",
    "not entitled",
    "access denied",
)
_PISTAS_LIMITE = ("rate limit", "429", "quota")


def _traducir_error(exc: Exception) -> Exception:
    if isinstance(exc, LLMError):
        return exc

    texto = f"{type(exc).__name__}: {exc}"
    logger.error("Error del SDK de Copilot: %s", texto)
    bajo = texto.lower()

    if any(p in bajo for p in _PISTAS_SESION):
        return LLMSinSesionError(
            "El token de GitHub caducó o la cuenta no tiene acceso a Copilot. "
            "Inicia sesión nuevamente."
        )
    if any(p in bajo for p in _PISTAS_LIMITE):
        return LLMError(
            "GitHub Copilot limitó las solicitudes. Intenta de nuevo en unos minutos."
        )
    if isinstance(exc, (TimeoutError, ConnectionError, OSError)):
        return LLMConnectionError(
            "No se pudo conectar con GitHub Copilot (tiempo de espera o red). "
            "Verifica la conexión a internet."
        )
    return LLMError(f"GitHub Copilot falló: {exc}")


# ---------------------------------------------------------------------------
# Sesión del SDK
# ---------------------------------------------------------------------------
async def _bloquear_herramientas(input_data, invocation):
    """Este chat solo genera texto: el agente de Copilot no puede ejecutar
    herramientas (shell, archivos, etc.) en el servidor."""
    return {
        "permissionDecision": "deny",
        "permissionDecisionReason": "Este chat no permite herramientas.",
    }


async def _cerrar(objeto: Any, *nombres: str) -> None:
    for nombre in nombres:
        metodo = getattr(objeto, nombre, None)
        if metodo is None:
            continue
        try:
            resultado = metodo()
            if asyncio.iscoroutine(resultado):
                await resultado
        except Exception as exc:  # noqa: BLE001 - nunca enmascarar el error original
            logger.warning("No se pudo cerrar con %s(): %s", nombre, exc)
        return


# Modelos que se prefieren (en este orden) cuando no se pide uno concreto o el
# pedido no está disponible en la cuenta del usuario.
_MODELOS_PREFERIDOS = (
    "gpt-4.1",
    "gpt-4o",
    "gpt-5-mini",
    "gpt-5",
    "claude-sonnet-4.5",
    "claude-sonnet-4",
)
_cache_modelos: dict[tuple[str, str], str] = {}


async def _resolver_modelo(cliente: Any, token: str, pedido: str) -> str:
    """Elige un modelo que la cuenta del usuario tenga habilitado.

    Cada cuenta de Copilot tiene su propio catálogo según plan y políticas de
    su organización. Si el modelo pedido no está, se usa el primero disponible
    de ``_MODELOS_PREFERIDOS``. El resultado se guarda por usuario y modelo.
    """
    clave = (hashlib.sha256(token.encode()).hexdigest(), pedido)
    if clave in _cache_modelos:
        return _cache_modelos[clave]

    try:
        modelos = await cliente.list_models()
    except Exception as exc:  # noqa: BLE001 - sin catálogo se usa el pedido tal cual
        logger.warning("No se pudo listar los modelos de Copilot: %s", exc)
        return pedido

    habilitados = [
        m.id
        for m in modelos
        if "embedding" not in m.id.lower()
        and (m.policy is None or getattr(m.policy, "state", "enabled") == "enabled")
    ]
    if not habilitados:
        return pedido

    explicito = pedido.lower() not in ("", "auto")
    if explicito and pedido in habilitados:
        elegido = pedido
    else:
        elegido = next((p for p in _MODELOS_PREFERIDOS if p in habilitados), habilitados[0])
        if explicito:
            logger.warning(
                "El modelo '%s' no está disponible para esta cuenta; se usará '%s'.",
                pedido,
                elegido,
            )
    logger.info(
        "Modelo de Copilot: %s (disponibles: %s)", elegido, ", ".join(habilitados)
    )

    if len(_cache_modelos) >= 256:
        _cache_modelos.clear()
    _cache_modelos[clave] = elegido
    return elegido


def _crear_cliente(token: str) -> CopilotClient:
    """Crea el cliente con el token del usuario.

    ``use_logged_in_user=False`` evita caer a un login local de la máquina.
    SDK: desde la 1.0 los argumentos son solo por nombre; las versiones
    anteriores recibían un dict, de ahí el respaldo.
    """
    try:
        return CopilotClient(github_token=token, use_logged_in_user=False)
    except TypeError:
        return CopilotClient({"github_token": token, "use_logged_in_user": False})


@asynccontextmanager
async def _sesion_copilot(
    token: str,
    modelo: str,
    sistema: str,
) -> AsyncIterator[Any]:
    """Abre un cliente y una sesión de Copilot con el token del usuario.

    Cada llamada arranca su propio cliente: es más lento (arranca el runtime
    de Copilot) pero evita compartir estado o credenciales entre usuarios y
    entre bucles de eventos. Para más rendimiento, ver "Scaling" en la doc.
    """
    cliente = _crear_cliente(token)
    sesion = None
    try:
        await cliente.start()
        modelo = await _resolver_modelo(cliente, token, modelo)
        config: dict[str, Any] = {
            "on_permission_request": PermissionHandler.approve_all,
            "model": modelo,
            "streaming": True,
            # El hook deniega cualquier herramienta antes de ejecutarla.
            "hooks": {"on_pre_tool_use": _bloquear_herramientas},
        }
        if sistema:
            config["system_message"] = {"mode": "append", "content": sistema}
        sesion = await cliente.create_session(**config)
        yield sesion
    finally:
        if sesion is not None:
            await _cerrar(sesion, "disconnect", "destroy")  # SDK: nombre según versión
        await _cerrar(cliente, "stop")


# ---------------------------------------------------------------------------
# Conversión de mensajes de LangChain
# ---------------------------------------------------------------------------
def _texto(contenido: Any) -> str:
    if isinstance(contenido, str):
        return contenido
    partes: list[str] = []
    for bloque in contenido or []:
        if isinstance(bloque, str):
            partes.append(bloque)
        elif isinstance(bloque, dict) and bloque.get("type") == "text":
            partes.append(str(bloque.get("text", "")))
    return "".join(partes)


def _a_prompt(mensajes: List[BaseMessage]) -> tuple[str, str]:
    """Devuelve (instrucciones de sistema, prompt) a partir del historial."""
    sistema: list[str] = []
    turnos: list[tuple[str, str]] = []
    for mensaje in mensajes:
        texto = _texto(mensaje.content).strip()
        if not texto:
            continue
        if isinstance(mensaje, SystemMessage):
            sistema.append(texto)
        elif isinstance(mensaje, AIMessage):
            turnos.append(("Asistente", texto))
        elif isinstance(mensaje, HumanMessage):
            turnos.append(("Usuario", texto))
        else:
            turnos.append((mensaje.type.capitalize(), texto))

    if not turnos:
        raise LLMError("No hay ningún mensaje para enviar a Copilot.")
    if len(turnos) == 1:
        prompt = turnos[0][1]
    else:
        historial = "\n\n".join(f"{rol}: {texto}" for rol, texto in turnos)
        prompt = (
            f"{historial}\n\n"
            "Responde únicamente al último mensaje del usuario, "
            "teniendo en cuenta la conversación anterior."
        )
    return "\n\n".join(sistema), prompt


def _extraer_json(texto: str) -> Any:
    """Extrae un objeto JSON de la respuesta, aunque venga en un bloque de
    código o rodeado de texto."""
    limpio = texto.strip()
    limpio = re.sub(r"^```(?:json)?\s*|\s*```$", "", limpio, flags=re.IGNORECASE).strip()
    try:
        return json.loads(limpio)
    except json.JSONDecodeError:
        pass
    inicio, fin = limpio.find("{"), limpio.rfind("}")
    if inicio != -1 and fin > inicio:
        return json.loads(limpio[inicio : fin + 1])
    raise ValueError("la respuesta no contiene un objeto JSON")


def _ejecutar_sync(corrutina: Coroutine[Any, Any, Any]) -> Any:
    """Ejecuta una corrutina desde código síncrono, haya o no un bucle activo."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(corrutina)
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, corrutina).result()


# ---------------------------------------------------------------------------
# Modelo de LangChain
# ---------------------------------------------------------------------------
class ChatGitHubCopilot(BaseChatModel):
    """Modelo de chat de LangChain sobre el SDK oficial de GitHub Copilot.

    Soporta invoke/ainvoke, astream y with_structured_output (vía JSON en el
    prompt). No soporta bind_tools ni temperature/max_tokens (el SDK no los
    expone).
    """

    github_token: str = Field(exclude=True, repr=False)
    model: str = DEFAULT_MODEL
    request_timeout: float = 120.0

    @property
    def _llm_type(self) -> str:
        return "github-copilot-sdk"

    @property
    def _identifying_params(self) -> dict[str, Any]:
        return {"model": self.model}

    def with_structured_output(
        self,
        schema: Any,
        *,
        include_raw: bool = False,
        **kwargs: Any,
    ):
        """Salida estructurada sin function calling.

        El SDK no expone tool calling de LangChain, así que se le pide al
        modelo un objeto JSON que cumpla el esquema y se valida el resultado.
        Acepta una clase pydantic (devuelve una instancia) o un esquema JSON /
        definición de función como dict (devuelve un dict). Ignora ``method``
        y demás kwargs para ser compatible con las llamadas existentes.
        """
        es_pydantic = isinstance(schema, type) and issubclass(schema, BaseModel)
        if es_pydantic:
            esquema = schema.model_json_schema()
        elif isinstance(schema, dict):
            esquema = schema.get("parameters") or schema
        else:
            raise NotImplementedError(
                "with_structured_output solo admite clases pydantic o esquemas dict."
            )

        instrucciones = SystemMessage(
            content=(
                "Responde ÚNICAMENTE con un objeto JSON válido que cumpla este "
                "esquema. No añadas texto, explicaciones ni bloques de código.\n"
                f"{json.dumps(esquema, ensure_ascii=False)}"
            )
        )

        def preparar(entrada: Any) -> List[BaseMessage]:
            return [instrucciones, *self._convert_input(entrada).to_messages()]

        def interpretar(mensaje: AIMessage) -> Any:
            texto = _texto(mensaje.content)
            try:
                datos = _extraer_json(texto)
                parsed = schema.model_validate(datos) if es_pydantic else datos
                error = None
            except (ValueError, ValidationError) as exc:
                logger.error(
                    "Respuesta sin el formato esperado (%s): %.200s", exc, texto
                )
                if not include_raw:
                    raise LLMError(
                        "Copilot devolvió una respuesta que no cumple el formato "
                        "esperado. Intenta de nuevo."
                    ) from exc
                parsed, error = None, exc
            if include_raw:
                return {"raw": mensaje, "parsed": parsed, "parsing_error": error}
            return parsed

        return RunnableLambda(preparar) | self | RunnableLambda(interpretar)

    async def _responder(self, mensajes: List[BaseMessage]) -> str:
        sistema, prompt = _a_prompt(mensajes)
        try:
            async with _sesion_copilot(self.github_token, self.model, sistema) as sesion:
                # send_and_wait tiene su propio timeout (60 s por defecto).
                respuesta = await asyncio.wait_for(
                    sesion.send_and_wait(prompt, timeout=self.request_timeout),
                    timeout=self.request_timeout + 5,
                )
        except Exception as exc:  # noqa: BLE001 - se traduce a un error de dominio
            traducido = _traducir_error(exc)
            if traducido is exc:
                raise
            raise traducido from exc

        contenido = getattr(getattr(respuesta, "data", None), "content", None)
        if not contenido:
            raise LLMError("GitHub Copilot no devolvió ninguna respuesta.")
        return str(contenido)

    def _generate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> ChatResult:
        texto = _ejecutar_sync(self._responder(messages))
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=texto))])

    async def _agenerate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[AsyncCallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> ChatResult:
        texto = await self._responder(messages)
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=texto))])

    async def _astream(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[AsyncCallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> AsyncIterator[ChatGenerationChunk]:
        sistema, prompt = _a_prompt(messages)
        cola: asyncio.Queue = asyncio.Queue()
        bucle = asyncio.get_running_loop()
        tarea: Optional[asyncio.Future] = None
        emitio = False

        def al_evento(evento: Any) -> None:
            tipo = str(getattr(evento.type, "value", evento.type))
            if tipo in _EVENTOS_DELTA:
                texto = getattr(evento.data, "delta_content", None)
                if texto:
                    bucle.call_soon_threadsafe(cola.put_nowait, texto)

        try:
            async with _sesion_copilot(self.github_token, self.model, sistema) as sesion:
                sesion.on(al_evento)
                tarea = asyncio.ensure_future(
                    sesion.send_and_wait(prompt, timeout=self.request_timeout)
                )
                tarea.add_done_callback(lambda _: cola.put_nowait(None))

                while True:
                    trozo = await asyncio.wait_for(
                        cola.get(), timeout=self.request_timeout
                    )
                    if trozo is None:
                        break
                    emitio = True
                    chunk = ChatGenerationChunk(message=AIMessageChunk(content=trozo))
                    if run_manager:
                        await run_manager.on_llm_new_token(trozo, chunk=chunk)
                    yield chunk

                respuesta = await tarea
                if not emitio:  # el SDK no emitió deltas: usar el mensaje final
                    final = getattr(getattr(respuesta, "data", None), "content", None)
                    if not final:
                        raise LLMError("GitHub Copilot no devolvió ninguna respuesta.")
                    yield ChatGenerationChunk(message=AIMessageChunk(content=str(final)))
        except Exception as exc:  # noqa: BLE001 - se traduce a un error de dominio
            traducido = _traducir_error(exc)
            if traducido is exc:
                raise
            raise traducido from exc
        finally:
            if tarea is not None and not tarea.done():
                tarea.cancel()


# ---------------------------------------------------------------------------
# API pública (misma que antes)
# ---------------------------------------------------------------------------
def _crear_llm(token: str | None = None) -> ChatGitHubCopilot:
    if not token or not token.strip():
        raise LLMSinSesionError("Inicia sesión con GitHub para usar el chat.")

    return ChatGitHubCopilot(
        github_token=token.strip(),
        model=_env("COPILOT_CHAT_MODEL", "COPILOT_MODEL", DEFAULT_MODEL),
        request_timeout=_float_env("LLM_TIMEOUT", None, 120.0),
    )


def obtener_llm(token: str | None = None) -> ChatGitHubCopilot:
    return _crear_llm(token)


def obtener_llm_disenador(token: str | None = None) -> ChatGitHubCopilot:
    # El SDK no permite limitar max_tokens; se mantiene la función por
    # compatibilidad con el resto del proyecto.
    return _crear_llm(token)