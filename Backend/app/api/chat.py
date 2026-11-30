import json
import logging
import re
from uuid import uuid4

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.api.auth import token_desde_cookies
from app.core.config_local import LLMError
from app.rag.embeddings import EmbeddingsError
from app.rag.generation import GenerationError, RespuestaRAG
from app.service.Consulta import consultar_stream
from app.rag.retrieval import RetrievalError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["chat"])

MAX_PREGUNTA = 4000


def _parsear_mensaje(data: str) -> tuple[str, str | None, str | None]:
    """Acepta pregunta, área y session_id/thread_id opcionales, o texto plano."""
    try:
        payload = json.loads(data)
    except json.JSONDecodeError:
        return data.strip(), None, None

    if isinstance(payload, str):
        return payload.strip(), None, None
    if not isinstance(payload, dict):
        return "", None, None

    pregunta = payload.get("question") or payload.get("content") or ""
    area = payload.get("area") or None
    session_id = payload.get("session_id", payload.get("thread_id"))
    if session_id is not None and (
        not isinstance(session_id, str)
        or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", session_id)
    ):
        raise ValueError("session_id debe ser un identificador de 1 a 128 caracteres.")
    return str(pregunta).strip(), str(area).strip() if area else None, session_id


def _serializar_fuentes(respuesta: RespuestaRAG) -> list[dict]:
    return [
        {
            "index": fuente.indice,
            "source": fuente.fuente,
            "area": fuente.area,
            "chunk": fuente.chunk_index,
            "score": round(fuente.score, 4),
        }
        for fuente in respuesta.fuentes
    ]


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()

    token = token_desde_cookies(websocket.cookies)
    if not token:
        await websocket.send_json(
            {
                "type": "error",
                "message": "Inicia sesión con GitHub para usar el chat.",
            }
        )
        await websocket.close(code=4401)
        return

    session_id = str(uuid4())
    try:
        while True:
            data = await websocket.receive_text()
            try:
                pregunta, area, _identificador = _parsear_mensaje(data)
            except ValueError as exc:
                await websocket.send_json({"type": "error", "message": str(exc)})
                continue

            if not pregunta:
                await websocket.send_json(
                    {"type": "error", "message": "Escribe una pregunta."}
                )
                continue
            if len(pregunta) > MAX_PREGUNTA:
                await websocket.send_json(
                    {
                        "type": "error",
                        "message": (
                            f"La pregunta no puede superar los {MAX_PREGUNTA} "
                            "caracteres."
                        ),
                    }
                )
                continue
            # La sesión la asigna el servidor en cada conexión. Aceptar un
            # session_id del cliente permitiría leer conversaciones ajenas
            # (IDOR) sin autenticación; el identificador solo se valida por
            # formato para no romper clientes antiguos.

            await websocket.send_json(
                {
                    "type": "status",
                    "message": "Analizando consulta...",
                }
            )

            try:
                async for evento in consultar_stream(
                    pregunta, area, session_id, token
                ):
                    if isinstance(evento, RespuestaRAG):
                        await websocket.send_json(
                            {
                                "type": "answer",
                                "content": evento.respuesta,
                                "sources": _serializar_fuentes(evento),
                            }
                        )
                        print("[RESPUESTA] Enviada por WebSocket", flush=True)
                    else:
                        await websocket.send_json(evento)
            except (
                EmbeddingsError,
                RetrievalError,
                GenerationError,
                LLMError,
            ) as exc:
                await websocket.send_json(
                    {"type": "error", "message": str(exc)}
                )
                continue
            except WebSocketDisconnect:
                raise
            except Exception:  # noqa: BLE001 - no tumbar el WebSocket
                logger.exception("Error inesperado procesando una consulta RAG")
                await websocket.send_json(
                    {
                        "type": "error",
                        "message": "No se pudo procesar la consulta. Intenta de nuevo.",
                    }
                )
                continue

    except WebSocketDisconnect:
        logger.info("Cliente desconectado del chat")
