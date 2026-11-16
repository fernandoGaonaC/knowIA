from pathlib import Path

from dotenv import load_dotenv
from langchain_ollama import ChatOllama
import os

load_dotenv(Path(__file__).resolve().parents[2] / ".env")


def obtener_llm():
    return ChatOllama(
        model=os.getenv("OLLAMA_CHAT_MODEL", "qwen2.5:3b"),
        temperature=float(os.getenv("OLLAMA_TEMPERATURE", "0")),
        base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
        keep_alive=-1,
        num_ctx=4096,
    )
