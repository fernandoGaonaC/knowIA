import logging
import os
from contextlib import asynccontextmanager
from urllib.parse import urlparse

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.Documentos import router as documentos_router
from app.api.auth import router as auth_router
from app.api.chat import router as chat_router
from app.service.startup_bootstrap import crear_startup_bootstrap_service

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Inicializa el almacén vectorial antes de aceptar tráfico.

    Cualquier fallo se registra y se ignora: la aplicación debe arrancar
    aunque Qdrant u Ollama no estén disponibles todavía.
    """
    try:
        bootstrap = crear_startup_bootstrap_service()
        await bootstrap.inicializar()
    except Exception:  # noqa: BLE001 - el arranque nunca debe caerse
        logger.exception("startup.bootstrap.error_inesperado")
    yield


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


# allow_credentials=True es obligatorio para que la cookie HttpOnly
# gh_session_token viaje entre el frontend y el backend en puertos distintos.
# FRONTEND_URL se incluye explícitamente en _origenes_permitidos().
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
