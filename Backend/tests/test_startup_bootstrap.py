import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from app.core.settings import Settings
from app.service.ingestion import (
    FalloIngesta,
    LocalMarkdownIngestionPipeline,
    ResumenIngesta,
    ResultadoIngesta,
)
from app.service.startup_bootstrap import (
    StartupBootstrapService,
    escanear_archivos_markdown,
)


def resultado(ruta: Path, area: str = "actas") -> ResultadoIngesta:
    return ResultadoIngesta(
        documento_id="doc-1",
        fuente=ruta.name,
        area=area,
        coleccion=f"{area}__nomic_embed_text_768",
        chunks=2,
        embedding_model="nomic-embed-text",
        embedding_dim=768,
    )


class CheckerFalso:
    def __init__(self, hay: bool = False, error: Exception | None = None) -> None:
        self.hay = hay
        self.error = error
        self.llamado = False

    async def hay_colecciones(self) -> bool:
        self.llamado = True
        if self.error:
            raise self.error
        return self.hay


class PipelineFalso:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.archivos: list[Path] = []

    def ingerir_archivos(self, archivos):
        self.archivos = list(archivos)
        if self.error:
            raise self.error
        return ResumenIngesta(
            procesados=tuple(resultado(archivo) for archivo in archivos),
        )


class StartupBootstrapServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.raiz = Path(self.temp.name)
        self.settings = Settings(
            documentos_dir=self.raiz,
            rag_auto_init=True,
        )

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _servicio(self, checker: CheckerFalso, pipeline: PipelineFalso):
        return StartupBootstrapService(self.settings, checker, pipeline)

    async def test_ingesta_si_qdrant_vacio_y_hay_md(self):
        archivo = self.raiz / "actas" / "acta.md"
        archivo.parent.mkdir()
        archivo.write_text("# Acta", encoding="utf-8")
        checker = CheckerFalso(hay=False)
        pipeline = PipelineFalso()

        await self._servicio(checker, pipeline).inicializar()

        self.assertTrue(checker.llamado)
        self.assertEqual(pipeline.archivos, [archivo])

    async def test_omite_si_qdrant_ya_tiene_colecciones(self):
        archivo = self.raiz / "acta.md"
        archivo.write_text("# Acta", encoding="utf-8")
        checker = CheckerFalso(hay=True)
        pipeline = PipelineFalso()

        await self._servicio(checker, pipeline).inicializar()

        self.assertEqual(pipeline.archivos, [])

    async def test_omite_si_no_hay_archivos_md(self):
        checker = CheckerFalso(hay=False)
        pipeline = PipelineFalso()

        await self._servicio(checker, pipeline).inicializar()

        self.assertTrue(checker.llamado)
        self.assertEqual(pipeline.archivos, [])

    async def test_no_propaga_error_de_qdrant(self):
        self.raiz.joinpath("acta.md").write_text("# Acta", encoding="utf-8")
        checker = CheckerFalso(error=RuntimeError("qdrant caido"))
        pipeline = PipelineFalso()

        await self._servicio(checker, pipeline).inicializar()

        self.assertEqual(pipeline.archivos, [])

    async def test_no_propaga_error_del_pipeline(self):
        self.raiz.joinpath("acta.md").write_text("# Acta", encoding="utf-8")
        checker = CheckerFalso(hay=False)
        pipeline = PipelineFalso(error=RuntimeError("ollama caido"))

        await self._servicio(checker, pipeline).inicializar()

        self.assertEqual(len(pipeline.archivos), 1)

    async def test_respeta_rag_auto_init_desactivado(self):
        self.settings = Settings(
            documentos_dir=self.raiz,
            rag_auto_init=False,
        )
        checker = CheckerFalso(hay=False)
        pipeline = PipelineFalso()

        await self._servicio(checker, pipeline).inicializar()

        self.assertFalse(checker.llamado)
        self.assertEqual(pipeline.archivos, [])

    async def test_escanear_solo_markdown_de_forma_recursiva(self):
        self.raiz.joinpath("a.md").write_text("a", encoding="utf-8")
        self.raiz.joinpath("b.txt").write_text("b", encoding="utf-8")
        sub = self.raiz / "sub"
        sub.mkdir()
        sub.joinpath("c.MD").write_text("c", encoding="utf-8")

        archivos = escanear_archivos_markdown(self.raiz)

        self.assertEqual([ruta.name for ruta in archivos], ["a.md", "c.MD"])


class LocalMarkdownIngestionPipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.raiz = Path(self.temp.name)
        self.pipeline = LocalMarkdownIngestionPipeline(self.raiz)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_deduce_area_desde_la_carpeta_y_aisla_fallos(self):
        acta = self.raiz / "actas" / "acta.md"
        acta.parent.mkdir()
        acta.write_text("# Acta", encoding="utf-8")
        roto = self.raiz / "finanzas" / "roto.md"
        roto.parent.mkdir()
        roto.write_bytes(b"\xff\xfe")

        with patch(
            "app.service.ingestion.ingerir_texto_markdown",
            return_value=resultado(acta),
        ) as ingerir:
            resumen = self.pipeline.ingerir_archivos([acta, roto])

        self.assertEqual(len(resumen.procesados), 1)
        self.assertEqual(len(resumen.fallidos), 1)
        self.assertEqual(resumen.fallidos[0].archivo, roto)
        ingerir.assert_called_once()
        self.assertEqual(ingerir.call_args.kwargs["area"], "actas")

    def test_usa_area_por_defecto_para_archivos_en_la_raiz(self):
        archivo = self.raiz / "suelto.md"
        archivo.write_text("# Suelto", encoding="utf-8")

        with patch(
            "app.service.ingestion.ingerir_texto_markdown",
            return_value=resultado(archivo, area="documentacion"),
        ) as ingerir:
            self.pipeline.ingerir_archivos([archivo])

        self.assertEqual(ingerir.call_args.kwargs["area"], "documentacion")


if __name__ == "__main__":
    unittest.main()
