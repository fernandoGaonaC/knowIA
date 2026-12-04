"""Carga de la configuración de hiperparámetros del pipeline RAG.

Los valores viven en ``Backend/config.yaml``. Si el archivo no existe o no es
válido se usan valores por defecto equivalentes a los que tenía el código antes
de centralizar la configuración. Las variables de entorno siguen teniendo
precedencia en los módulos que ya las soportaban (por ejemplo ``RAG_TOP_K``),
de modo que el despliegue actual no cambia de comportamiento.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parents[2]
CONFIG_PATH = BASE_DIR / "config.yaml"


@dataclass(frozen=True)
class ChunkingConfig:
    chunk_size: int = 1200
    chunk_overlap: int = 200
    max_chars: int = 1550


@dataclass(frozen=True)
class EmbeddingsConfig:
    model: str = "nomic-embed-text"
    base_url: str = "http://localhost:11434"
    document_prefix: str = "search_document: "
    query_prefix: str = "search_query: "
    dimension: int | None = 768


@dataclass(frozen=True)
class RetrievalConfig:
    top_k: int = 5
    score_threshold: float = 0.2
    por_coleccion: int = 4
    max_por_documento: int = 2


@dataclass(frozen=True)
class LLMConfig:
    model: str = "claude-sonnet-4.5"
    timeout: float = 120.0


@dataclass(frozen=True)
class RagConfig:
    chunking: ChunkingConfig = field(default_factory=ChunkingConfig)
    embeddings: EmbeddingsConfig = field(default_factory=EmbeddingsConfig)
    retrieval: RetrievalConfig = field(default_factory=RetrievalConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)


def _seccion(raiz: dict[str, Any], nombre: str) -> dict[str, Any]:
    rag = raiz.get("rag")
    if not isinstance(rag, dict):
        return {}
    seccion = rag.get(nombre)
    return seccion if isinstance(seccion, dict) else {}


def _entero(datos: dict[str, Any], clave: str, default: int) -> int:
    try:
        return int(datos.get(clave, default))
    except (TypeError, ValueError):
        return default


def _flotante(datos: dict[str, Any], clave: str, default: float) -> float:
    try:
        return float(datos.get(clave, default))
    except (TypeError, ValueError):
        return default


def _texto(datos: dict[str, Any], clave: str, default: str) -> str:
    valor = datos.get(clave)
    if valor is None:
        return default
    texto = str(valor)
    return texto if texto.strip() else default


def _dimension(datos: dict[str, Any], default: int | None) -> int | None:
    valor = datos.get("dimension")
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return default
    try:
        return int(valor)
    except (TypeError, ValueError):
        return default


def _construir(datos: dict[str, Any]) -> RagConfig:
    chunking = _seccion(datos, "chunking")
    embeddings = _seccion(datos, "embeddings")
    retrieval = _seccion(datos, "retrieval")
    llm = _seccion(datos, "llm")

    return RagConfig(
        chunking=ChunkingConfig(
            chunk_size=_entero(chunking, "chunk_size", 1200),
            chunk_overlap=_entero(chunking, "chunk_overlap", 200),
            max_chars=_entero(chunking, "max_chars", 1550),
        ),
        embeddings=EmbeddingsConfig(
            model=_texto(embeddings, "model", "nomic-embed-text"),
            base_url=_texto(embeddings, "base_url", "http://localhost:11434"),
            document_prefix=_texto(
                embeddings, "document_prefix", "search_document: "
            ),
            query_prefix=_texto(embeddings, "query_prefix", "search_query: "),
            dimension=_dimension(embeddings, 768),
        ),
        retrieval=RetrievalConfig(
            top_k=_entero(retrieval, "top_k", 5),
            score_threshold=_flotante(retrieval, "score_threshold", 0.2),
            por_coleccion=_entero(retrieval, "por_coleccion", 4),
            max_por_documento=_entero(retrieval, "max_por_documento", 2),
        ),
        llm=LLMConfig(
            model=_texto(llm, "model", "claude-sonnet-4.5"),
            timeout=_flotante(llm, "timeout", 120.0),
        ),
    )


@lru_cache(maxsize=1)
def obtener_config_rag() -> RagConfig:
    """Devuelve la configuración RAG una sola vez por proceso."""
    if not CONFIG_PATH.exists():
        logger.warning(
            "config.no_encontrada ruta=%s; se usan valores por defecto",
            CONFIG_PATH,
        )
        return RagConfig()

    try:
        with CONFIG_PATH.open(encoding="utf-8") as archivo:
            datos = yaml.safe_load(archivo) or {}
    except (OSError, yaml.YAMLError) as exc:
        logger.error(
            "config.invalida ruta=%s error=%s; se usan valores por defecto",
            CONFIG_PATH,
            exc,
        )
        return RagConfig()

    if not isinstance(datos, dict):
        logger.error(
            "config.formato_invalido ruta=%s; se usan valores por defecto",
            CONFIG_PATH,
        )
        return RagConfig()

    return _construir(datos)
