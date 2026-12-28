from functools import lru_cache
from pathlib import Path
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]
REPO_DIR = BASE_DIR.parent
DEFAULT_OBSIDIAN_ACTAS_DIR = (
    Path.home() / "Obsidian_Dev_Logs" / "knowIA" / "Actas"
)


class Settings(BaseSettings):
    """Configuración del servicio.

    La configuración de entorno se lee desde el archivo ``.env`` de la raíz.
    El resto de valores (timeout, colección, ingesta y arranque) están fijados
    en el código.
    """

    model_config = SettingsConfigDict(
        env_file=REPO_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Qdrant (direcciones desde .env) ---
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str | None = None

    # --- Sincronización de actas locales de Obsidian ---
    # Si está vacío se resuelve en tiempo de ejecución a
    # ~/Obsidian_Dev_Logs/knowIA/Actas (ver validador inferior).
    obsidian_actas_dir: Path = Field(
        default_factory=lambda: Path.home()
        / "Obsidian_Dev_Logs"
        / "knowIA"
        / "Actas"
    )

    # --- Copia local de los Markdown convertidos (BASE_DOCUMENTAL_DIR) ---
    # Si no se configura, queda un nivel por encima de la raíz del repositorio.
    base_documental_dir: Path = Field(
        default_factory=lambda: BASE_DIR.parent.parent / "BaseDocumental"
    )

    @field_validator("qdrant_url", mode="before")
    @classmethod
    def _url_por_defecto(cls, valor: object) -> object:
        if isinstance(valor, str) and not valor.strip():
            return "http://localhost:6333"
        return valor

    @field_validator("qdrant_api_key", mode="before")
    @classmethod
    def _vacio_a_none(cls, valor: object) -> object:
        if isinstance(valor, str) and not valor.strip():
            return None
        return valor

    # --- Valores fijos en código ---
    @property
    def qdrant_timeout(self) -> float:
        return 10.0

    @property
    def qdrant_collection(self) -> str | None:
        return None

    @property
    def documentos_dir(self) -> Path:
        return BASE_DIR / "data"

    @property
    def rag_auto_init(self) -> bool:
        return True

    @property
    def rag_startup_area_default(self) -> str:
        return "documentacion"

    @field_validator("obsidian_actas_dir", mode="before")
    @classmethod
    def _directorio_actas_obsidian(cls, valor: object) -> Path:
        if valor is None or (isinstance(valor, str) and not valor.strip()):
            return Path.home() / "Obsidian_Dev_Logs" / "knowIA" / "Actas"
        ruta = Path(str(valor)).expanduser()
        return ruta if ruta.is_absolute() else (BASE_DIR / ruta)

    @field_validator("base_documental_dir", mode="before")
    @classmethod
    def _directorio_base_documental(cls, valor: object) -> Path:
        if valor is None or (isinstance(valor, str) and not valor.strip()):
            return BASE_DIR.parent.parent / "BaseDocumental"
        ruta = Path(str(valor)).expanduser()
        return ruta if ruta.is_absolute() else (BASE_DIR.parent / ruta).resolve()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Devuelve una única instancia de configuración por proceso."""
    return Settings()
