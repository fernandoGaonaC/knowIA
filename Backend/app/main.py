import os
from urllib.parse import urlparse
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.Documentos import router as documentos_router
from app.api.auth import router as auth_router
from app.api.chat import router as chat_router

app = FastAPI()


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
