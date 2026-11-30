"""Configuración central del backend basada en pydantic-settings.

Las variables se leen del entorno y, si no existen, del archivo ``.env``
ubicado en la raíz de ``Backend/``.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Variables de configuración del servicio.

    Los nombres de los campos se mapean automáticamente a variables de
    entorno en mayúsculas (por ejemplo ``qdrant_url`` -> ``QDRANT_URL``).
    """

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Qdrant ---
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str | None = None
    qdrant_timeout: float = 10.0
    # Si se indica, el arranque solo comprueba esa colección. Si se deja
    # vacío, se considera inicializado cuando existe cualquier colección.
    qdrant_collection: str | None = None

    # --- Ingesta local / arranque automático ---
    documentos_dir: Path = BASE_DIR / "documentos"
    rag_auto_init: bool = True
    rag_startup_area_default: str = "documentacion"

    @field_validator("qdrant_url", mode="before")
    @classmethod
    def _url_por_defecto(cls, valor: object) -> object:
        if isinstance(valor, str) and not valor.strip():
            return "http://localhost:6333"
        return valor

    @field_validator("qdrant_api_key", "qdrant_collection", mode="before")
    @classmethod
    def _vacio_a_none(cls, valor: object) -> object:
        if isinstance(valor, str) and not valor.strip():
            return None
        return valor

    @field_validator("documentos_dir", mode="before")
    @classmethod
    def _directorio_absoluto(cls, valor: object) -> object:
        if valor is None or (isinstance(valor, str) and not valor.strip()):
            return BASE_DIR / "documentos"
        ruta = Path(str(valor)).expanduser()
        return ruta if ruta.is_absolute() else (BASE_DIR / ruta)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Devuelve una única instancia de configuración por proceso."""
    return Settings()
