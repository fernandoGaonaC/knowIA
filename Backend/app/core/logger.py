import logging
import sys
from loguru import logger

# Tupla: (color_texto, color_fondo)
ESTILOS_AGENTES = {
    "orquestador": ("white", "MAGENTA"),
    "investigador": ("black", "CYAN"),
    
    "CLASIFICADOR": ("CYAN", "white"),
    
    "validador": ("white", "BLUE"),

    "consultor": ("black", "GREEN"),
    
    "escritor": ("white", "LIGHT-BLUE"),
    
    "respuesta": ("black", "LIGHT-GREEN"),

    "tiempo": ("light-black", None),
    "sistema": ("light-yellow", None),
}


def formato_dinamico(record):
    agente = record["extra"].get("agente", "sistema")
    fg, bg = ESTILOS_AGENTES.get(agente, ("white", None))
    texto_badge = f" {agente.upper():^15} "

    if bg:
        etiqueta = f"<{bg}><{fg}><b>{texto_badge}</b></{fg}></{bg}>"
    else:
        etiqueta = f"<{fg}><b>{texto_badge}</b></{fg}>"

    return (
        "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
        "<level>{level: <8}</level> | "
        f"{etiqueta} | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan> - "
        "<level>{message}</level>\n{exception}"
    )


class InterceptHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        try:
            level = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno

        frame, depth = sys._getframe(6), 6
        while frame and frame.f_code.co_filename == logging.__file__:
            frame = frame.f_back
            depth += 1

        logger.opt(depth=depth, exception=record.exc_info).log(
            level, record.getMessage()
        )


def setup_logging():
    logger.remove()
    logger.configure(extra={"agente": "sistema"})

    logger.level("AGENTE", no=25, color="<cyan>")

    logger.add(
        sys.stdout,
        format=formato_dinamico,
        colorize=True,
        level="INFO",  # Como 25 >= 20, mostrará tanto INFO como AGENTE
        enqueue=True,
    )

    logging.basicConfig(handlers=[InterceptHandler()], level=logging.INFO, force=True)

    for noisy_logger in ("httpx", "httpcore", "qdrant_client", "urllib3"):
        logging.getLogger(noisy_logger).setLevel(logging.WARNING)

    for logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access", "fastapi"):
        logging_logger = logging.getLogger(logger_name)
        logging_logger.handlers = [InterceptHandler()]
        logging_logger.propagate = False


setup_logging()
