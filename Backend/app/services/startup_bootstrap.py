"""Servicio coordinador de inicialización del almacén vectorial.

Valida Qdrant y, si la base está vacía y hay documentos locales, dispara el
pipeline de ingesta existente antes de que FastAPI empiece a recibir tráfico.
La lógica de arranque no conoce los detalles de chunking/embeddings/Qdrant:
depende de dos contratos (checker y pipeline) que se inyectan.
"""

from __future__ import annotations

import asyncio
import logging
import time
from pathlib import Path
from typing import Protocol

from app.core.settings import Settings, get_settings
from app.rag.ingestion.loader import (
    IngestionPipeline,
    LocalMarkdownIngestionPipeline,
    ResumenIngesta,
    escanear_archivos_markdown,
)
from app.rag.vectordb.qdrant_rest import AsyncQdrantRestClient

logger = logging.getLogger(__name__)


class CollectionChecker(Protocol):
    """Contrato para comprobar si Qdrant ya tiene datos."""

    async def hay_colecciones(self) -> bool:
        ...


class AsyncQdrantCollectionChecker:
    """Comprueba el estado de Qdrant con el cliente REST asíncrono."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def hay_colecciones(self) -> bool:
        cliente = AsyncQdrantRestClient(
            url=self._settings.qdrant_url,
            api_key=self._settings.qdrant_api_key,
            timeout=self._settings.qdrant_timeout,
        )
        try:
            if self._settings.qdrant_collection:
                return await cliente.collection_exists(
                    self._settings.qdrant_collection
                )
            colecciones = await cliente.get_collections()
            return bool(colecciones.collections)
        finally:
            await cliente.close()


class StartupBootstrapService:
    """Coordina la validación e inicialización del RAG al arrancar.

    Regla de disparo:
    * Hay archivos ``.md`` locales y Qdrant no tiene colecciones -> ingesta.
    * Ya hay colecciones o no hay archivos -> se omite y se registra el motivo.
    * Cualquier fallo se registra y se traga para no tumbar ``uvicorn``.
    """

    def __init__(
        self,
        settings: Settings,
        checker: CollectionChecker,
        pipeline: IngestionPipeline,
    ) -> None:
        self._settings = settings
        self._checker = checker
        self._pipeline = pipeline

    async def inicializar(self) -> None:
        if not self._settings.rag_auto_init:
            logger.info("startup.omitido motivo=rag_auto_init_desactivado")
            return

        try:
            hay_colecciones = await self._checker.hay_colecciones()
        except Exception:  # noqa: BLE001 - el arranque no debe caerse
            logger.exception(
                "startup.qdrant.error_validacion url=%s; se omite la ingesta",
                self._settings.qdrant_url,
            )
            return

        if hay_colecciones:
            logger.info(
                "startup.omitido motivo=qdrant_ya_inicializado coleccion=%s",
                self._settings.qdrant_collection or "*",
            )
            return

        try:
            archivos = await asyncio.to_thread(
                escanear_archivos_markdown,
                self._settings.documentos_dir,
            )
        except Exception:  # noqa: BLE001 - el arranque no debe caerse
            logger.exception(
                "startup.archivos.error_escaneo directorio=%s",
                self._settings.documentos_dir,
            )
            return

        if not archivos:
            logger.info(
                "startup.omitido motivo=sin_archivos_md directorio=%s",
                self._settings.documentos_dir,
            )
            return

        logger.info(
            "startup.ingesta.inicio archivos=%d directorio=%s",
            len(archivos),
            self._settings.documentos_dir,
        )
        inicio = time.monotonic()

        try:
            resumen: ResumenIngesta = await asyncio.to_thread(
                self._pipeline.ingerir_archivos,
                archivos,
            )
        except Exception:  # noqa: BLE001 - el arranque no debe caerse
            logger.exception("startup.ingesta.error_inesperado")
            return

        duracion = time.monotonic() - inicio
        if resumen.procesados:
            logger.info(
                "startup.ingesta.completado procesados=%d fallidos=%d "
                "duracion=%.2fs",
                len(resumen.procesados),
                len(resumen.fallidos),
                duracion,
            )
        else:
            logger.error(
                "startup.ingesta.sin_exito archivos=%d fallidos=%d duracion=%.2fs",
                len(archivos),
                len(resumen.fallidos),
                duracion,
            )


def crear_startup_bootstrap_service(
    settings: Settings | None = None,
) -> StartupBootstrapService:
    """Construye el coordinador con sus dependencias concretas.

    Es el único punto de la aplicación que conoce las implementaciones; el
    resto del servicio recibe interfaces.
    """
    configuracion = settings or get_settings()
    return StartupBootstrapService(
        settings=configuracion,
        checker=AsyncQdrantCollectionChecker(configuracion),
        pipeline=LocalMarkdownIngestionPipeline(
            raiz=configuracion.documentos_dir,
            area_por_defecto=configuracion.rag_startup_area_default,
        ),
    )
