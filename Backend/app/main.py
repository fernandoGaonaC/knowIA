import asyncio
import os
from contextlib import asynccontextmanager, suppress
from loguru import logger
from urllib.parse import urlparse
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import app.core.logger  
from app.api.Documentos import router as documentos_router
from app.api.auth import router as auth_router
from app.api.chat import router as chat_router
from app.services.obsidian_actas import sincronizar_actas_en_segundo_plano
from app.services.startup_bootstrap import crear_startup_bootstrap_service


_tareas_actas: set[asyncio.Task[None]] = set()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Inicializa el almacén vectorial antes de aceptar tráfico.
    Cualquier fallo se registra y se ignora: la aplicación debe arrancar
    aunque Qdrant u Ollama no estén disponibles todavía. La sincronización de
    actas de Obsidian se lanza en segundo plano para no retrasar el arranque.
    """
    try:
        bootstrap = crear_startup_bootstrap_service()
        await bootstrap.inicializar()
    except Exception:  # noqa: BLE001 - el arranque nunca debe caerse
        # logger.exception registra el error en rojo + el traceback completo
        logger.exception("startup.bootstrap.error_inesperado")

    tarea_actas = asyncio.create_task(
        sincronizar_actas_en_segundo_plano(),
        name="obsidian-actas-sync",
    )
    _tareas_actas.add(tarea_actas)
    tarea_actas.add_done_callback(_tareas_actas.discard)

    try:
        yield
    finally:
        if not tarea_actas.done():
            tarea_actas.cancel()
        with suppress(asyncio.CancelledError):
            await tarea_actas


app = FastAPI(lifespan=lifespan)


def _origen(url: str) -> str | None:
    parsed = urlparse(url.strip())
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}"
    return None


def _origenes_permitidos() -> list[str]:
    origenes = {
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    }
    frontend = os.getenv("FRONTEND_URL", "")
    if frontend:
        origen = _origen(frontend)
        if origen:
            origenes.add(origen)

    for extra in os.getenv("CORS_ORIGINS", "").split(","):
        origen = _origen(extra)
        if origen:
            origenes.add(origen)
    return sorted(origenes)


app.add_middleware(
    CORSMiddleware,
    allow_origins=_origenes_permitidos(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(documentos_router)
app.include_router(chat_router)


@app.get("/")
def health_check():
    return {"status": "ok"}
