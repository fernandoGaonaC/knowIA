import os
from pathlib import Path
from dotenv import load_dotenv
from langchain_ollama import ChatOllama

load_dotenv(Path(__file__).resolve().parents[2] / ".env")


def _crear_llm(variable_tokens: str, tokens_por_defecto: int) -> ChatOllama:
    return ChatOllama(
        model=os.getenv("OLLAMA_CHAT_MODEL", "llama3.1"),
        temperature=float(os.getenv("OLLAMA_TEMPERATURE", "0")),
        base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
        keep_alive=-1,
        num_ctx=4096,
        # Evita generaciones desbocadas que dejan a Ollama ocupado.
        num_predict=int(os.getenv(variable_tokens, str(tokens_por_defecto))),
        client_kwargs={
            "timeout": float(os.getenv("OLLAMA_TIMEOUT", "120")),
        },
    )


def obtener_llm() -> ChatOllama:
    return _crear_llm("OLLAMA_NUM_PREDICT", 1536)


def obtener_llm_disenador() -> ChatOllama:
    # El diagrama es breve; un límite menor evita reintentos largos del agente.
    return _crear_llm("OLLAMA_NUM_PREDICT_DISENADOR", 512)
