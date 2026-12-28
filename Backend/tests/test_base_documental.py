"""Pruebas de la copia de Markdown a la carpeta BaseDocumental."""

from __future__ import annotations

import io
import logging
import threading
import time
from pathlib import Path

import pytest
from starlette.datastructures import UploadFile

from app.core.settings import BASE_DIR, REPO_DIR, Settings
from app.rag.ingestion.loader import ResultadoIngesta
from app.services import base_documental, documentos


def test_guarda_en_subcarpeta_por_area_y_crea_directorio(tmp_path: Path):
    destino_base = tmp_path / "BaseDocumental"
    assert not destino_base.exists()

    ruta = base_documental.guardar_copia_markdown(
        "# Informe\n\nContenido exacto.",
        "Informe Final.PDF",
        "Finanzas 2026",
        directorio=destino_base,
    )

    esperada = destino_base / "finanzas_2026" / "Informe Final.md"
    assert ruta == esperada
    assert esperada.read_text(encoding="utf-8") == "# Informe\n\nContenido exacto."
    # Sin temporales residuales tras el reemplazo atómico.
    assert sorted(p.name for p in esperada.parent.iterdir()) == ["Informe Final.md"]


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("Acta.PDF", "Acta.md"),
        ("notas.txt", "notas.md"),
        ("ya.md", "ya.md"),
        ("informe.final.docx", "informe.final.md"),
        ("../../secreto.pdf", "secreto.md"),
        ("..\\..\\malo.docx", "malo.md"),
        ("a:b?c.pdf", "a_b_c.md"),
        ("  .pdf", "documento.md"),
        ("CON.pdf", "_CON.md"),
    ],
)
def test_nombre_markdown_conserva_nombre_original(entrada: str, esperado: str):
    assert base_documental.nombre_markdown_original(entrada) == esperado


def test_error_de_guardado_se_registra_y_no_propaga(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
):
    def fallar(*_args, **_kwargs):
        raise OSError("disco lleno")

    monkeypatch.setattr(base_documental.os, "replace", fallar)

    with caplog.at_level(logging.ERROR, logger=base_documental.__name__):
        resultado = base_documental.guardar_copia_markdown(
            "contenido",
            "Informe.pdf",
            "finanzas",
            directorio=tmp_path,
        )

    assert resultado is None
    assert any(
        "base_documental.error_guardado" in registro.getMessage()
        for registro in caplog.records
    )
    # El temporal se limpia aunque el reemplazo falle.
    assert list((tmp_path / "finanzas").iterdir()) == []


def test_programar_guardado_se_ejecuta_en_segundo_plano(tmp_path: Path):
    base_documental.programar_guardado_copia(
        "contenido copiado",
        "Reporte.pdf",
        "finanzas",
        directorio=tmp_path,
    )

    esperada = tmp_path / "finanzas" / "Reporte.md"
    limite = time.monotonic() + 3
    while not esperada.exists() and time.monotonic() < limite:
        time.sleep(0.02)

    assert esperada.read_text(encoding="utf-8") == "contenido copiado"


def test_programar_guardado_no_propaga_errores(monkeypatch: pytest.MonkeyPatch):
    evento = threading.Event()

    def fallar(*_args, **_kwargs):
        evento.set()
        raise RuntimeError("fallo simulado")

    monkeypatch.setattr(base_documental, "guardar_copia_markdown", fallar)

    # No debe lanzar aunque la tarea falle dentro del pool.
    base_documental.programar_guardado_copia("x", "a.pdf", "finanzas")
    assert evento.wait(timeout=3)


def test_almacenar_docs_programa_copia_tras_convertir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(documentos, "DIRECTORIO_RAG", tmp_path / "rag")
    eventos: list[object] = []

    def convertir(file, file_path_md, extension):
        eventos.append(("convertir", extension))
        return {"texto_contenido": "# Markdown convertido"}

    def copiar(contenido, filename, area):
        eventos.append(("copiar", contenido, filename, area))

    def ingerir(texto, *, area, fuente, documento_id, token):
        eventos.append(("ingerir", texto, area, fuente))
        return ResultadoIngesta(
            documento_id=documento_id,
            fuente=fuente,
            area=area,
            coleccion=f"{area}__modelo_4",
            chunks=1,
            embedding_model="modelo",
            embedding_dim=4,
        )

    monkeypatch.setattr(documentos, "convertir_a_markdown", convertir)
    monkeypatch.setattr(documentos, "programar_guardado_copia", copiar)
    monkeypatch.setattr(documentos, "ingerir_texto_markdown", ingerir)

    archivo = UploadFile(filename="Reporte.pdf", file=io.BytesIO(b"%PDF"))
    resultado = documentos.almacenar_Docs(archivo, "Finanzas", "token")

    assert resultado["chunks"] == 1
    assert eventos == [
        ("convertir", ".pdf"),
        ("copiar", "# Markdown convertido", "Reporte.pdf", "finanzas"),
        ("ingerir", "# Markdown convertido", "finanzas", "Reporte.pdf"),
    ]


def test_almacenar_docs_continua_si_falla_la_copia(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(documentos, "DIRECTORIO_RAG", tmp_path / "rag")
    monkeypatch.setattr(
        documentos,
        "convertir_a_markdown",
        lambda *_args: {"texto_contenido": "# Texto"},
    )

    def ingerir(texto, *, area, fuente, documento_id, token):
        return ResultadoIngesta(
            documento_id=documento_id,
            fuente=fuente,
            area=area,
            coleccion=f"{area}__modelo_4",
            chunks=1,
            embedding_model="modelo",
            embedding_dim=4,
        )

    monkeypatch.setattr(documentos, "ingerir_texto_markdown", ingerir)

    evento = threading.Event()

    def fallar(*_args, **_kwargs):
        evento.set()
        raise OSError("sin permisos")

    monkeypatch.setattr(base_documental, "guardar_copia_markdown", fallar)

    archivo = UploadFile(filename="Reporte.docx", file=io.BytesIO(b"docx"))
    resultado = documentos.almacenar_Docs(archivo, "Finanzas", "token")

    assert resultado["chunks"] == 1
    assert evento.wait(timeout=3)


def test_ruta_por_defecto_queda_al_nivel_del_repo(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.delenv("BASE_DOCUMENTAL_DIR", raising=False)
    configuracion = Settings(_env_file=None)
    assert configuracion.base_documental_dir == (
        BASE_DIR.parent.parent / "BaseDocumental"
    )


def test_settings_carga_el_env_de_la_raiz():
    assert Settings.model_config["env_file"] == REPO_DIR / ".env"


def test_ruta_base_documental_se_carga_del_entorno(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    ruta_configurada = tmp_path / "Documentos"
    monkeypatch.setenv("BASE_DOCUMENTAL_DIR", str(ruta_configurada))

    configuracion = Settings(_env_file=None)

    assert configuracion.base_documental_dir == ruta_configurada


def test_ruta_relativa_base_documental_se_resuelve_desde_repo(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv("BASE_DOCUMENTAL_DIR", "../BaseDocumental")

    configuracion = Settings(_env_file=None)

    assert configuracion.base_documental_dir == (
        BASE_DIR.parent.parent / "BaseDocumental"
    )
