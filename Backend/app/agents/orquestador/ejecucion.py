from functools import lru_cache

from app.agents.orquestador.graph import construir_grafo
from app.core.config_local import obtener_llm


@lru_cache(maxsize=1)
def obtener_grafo():
    return construir_grafo(obtener_llm())

