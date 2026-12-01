import logging
import sys
from loguru import logger

# Paleta de colores por tipo de agente
COLORES_AGENTES = {
    "orquestador": "magenta",
    "investigador": "cyan",
    "ejecutor_codigo": "yellow",
    "validador": "blue",
    "sistema": "white",
}


def formato_dinamico(record):
    # Extrae el nombre del agente o usa 'sistema' por defecto (ej. logs de Uvicorn)
    agente = record["extra"].get("agente", "sistema")
    color = COLORES_AGENTES.get(agente, "white")

    return (
        "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
        "<level>{level: <8}</level> | "
        f"<{color}><b>[{{extra[agente]}}]</b></{color}> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan> - "
        "<level>{message}</level>\n"
    )


class InterceptHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        try:
            level = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno

        frame, depth = logging.currentframe(), 2
        while frame and frame.f_code.co_filename == logging.__file__:
            frame = frame.f_back
            depth += 1

        logger.opt(depth=depth, exception=record.exc_info).log(
            level, record.getMessage()
        )


def setup_logging():
    logger.remove()
    
    # Valor por defecto para logs que no vengan de un agente (FastAPI, Uvicorn, etc.)
    logger.configure(extra={"agente": "sistema"})

    logger.add(
        sys.stdout,
        format=formato_dinamico,
        colorize=True,
        level="INFO",
    )

    logging.basicConfig(handlers=[InterceptHandler()], level=0, force=True)

    for logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access", "fastapi"):
        logging_logger = logging.getLogger(logger_name)
        logging_logger.handlers = [InterceptHandler()]
        logging_logger.propagate = False


setup_logging()
