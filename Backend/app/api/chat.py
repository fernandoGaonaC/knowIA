import asyncio
import json
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.rag.embeddings import EmbeddingsError
from app.rag.generation import GenerationError, RespuestaRAG
from app.rag.pipeline import responder
from app.rag.retrieval import RetrievalError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["chat"])

MAX_PREGUNTA = 4000


def _parsear_mensaje(data: str) -> tuple[str, str | None]:
    """Acepta JSON {"question": "...", "area": "..."} o texto plano."""
    try:
        payload = json.loads(data)
    except json.JSONDecodeError:
        return data.strip(), None

    if isinstance(payload, str):
        return payload.strip(), None
    if not isinstance(payload, dict):
        return "", None

    pregunta = payload.get("question") or payload.get("content") or ""
    area = payload.get("area") or None
    return str(pregunta).strip(), str(area).strip() if area else None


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
    # TODO: autenticar el WebSocket antes de exponer el RAG fuera de localhost.
    await websocket.accept()
    try:
        while True:
            data = await websocket.receive_text()
            pregunta, area = _parsear_mensaje(data)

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

            await websocket.send_json(
                {
                    "type": "status",
                    "message": "Buscando en los documentos...",
                }
            )

            try:
                respuesta = await asyncio.to_thread(responder, pregunta, area)
            except (EmbeddingsError, RetrievalError, GenerationError) as exc:
                await websocket.send_json(
                    {"type": "error", "message": str(exc)}
                )
                continue
            except Exception:  # noqa: BLE001 - no tumbar el WebSocket
                logger.exception("Error inesperado procesando una consulta RAG")
                await websocket.send_json(
                    {
                        "type": "error",
                        "message": "No se pudo procesar la consulta. Intenta de nuevo.",
                    }
                )
                continue

            await websocket.send_json(
                {
                    "type": "answer",
                    "content": respuesta.respuesta,
                    "sources": _serializar_fuentes(respuesta),
                }
            )
    except WebSocketDisconnect:
        logger.info("Cliente desconectado del chat")
