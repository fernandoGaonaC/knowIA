from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.Usuarios import router as usuarios_router
from app.api.Documentos import router as documentos_router
from app.api.chat import router as chat_router

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(usuarios_router)
app.include_router(documentos_router)
app.include_router(chat_router)


@app.get("/")
def health_check():
    return {"status": "healthy"}