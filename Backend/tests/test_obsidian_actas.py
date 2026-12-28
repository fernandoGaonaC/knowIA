"""Pruebas de sincronización de actas locales de Obsidian con Qdrant.

No usan red ni servicios externos: se sustituye el cliente Qdrant por uno en
memoria y la generación de embeddings por vectores deterministas, pero se
ejecuta el pipeline real ``ingerir_texto_markdown`` (chunking, payload,
colección y upsert).
"""

from __future__ import annotations

import asyncio
import hashlib
import threading
import time
from pathlib import Path

import pytest

from app.core.settings import Settings
from app.rag.ingestion import loader
from app.rag.vectordb import vector_store
from app.rag.vectordb.qdrant_rest import (
    CollectionDescription,
    CollectionsResponse,
    CollectionInfo,
    ConfigInfo,
    ParamsInfo,
    Punto,
    VectoresInfo,
)
from app.services.obsidian_actas import (
    ResumenSyncActas,
    calcular_content_hash,
    extraer_frontmatter,
    sync_obsidian_actas,
)

ACTA = """---
proyecto: "knowIA"
fecha: "2026-12-16 09:00"
autores: ["Ana Perez", "Luis Gomez"]
ramas: ["feature/obsidian-sync"]
tipo: acta-sesion
---

# Acta de Sesion — knowIA

Se implemento la sincronizacion de actas con [[feature-obsidian-sync|feature/obsidian-sync]].
"""


def _coincide_filtro(payload: dict, filtro: dict | None) -> bool:
    if not filtro:
        return True
    for condicion in filtro.get("must", []):
        clave = condicion["key"]
        valor = payload.get(clave)
        if "match" in condicion and valor != condicion["match"].get("value"):
            return False
        if "range" in condicion:
            if not isinstance(valor, (int, float)):
                return False
            rango = condicion["range"]
            if "gte" in rango and valor < rango["gte"]:
                return False
    return True


class QdrantEnMemoria:
    """Doble mínimo del cliente REST síncrono de Qdrant."""

    def __init__(self) -> None:
        self.collections: dict[str, dict] = {}
        self.upsert_calls = 0

    def close(self) -> None:
        pass

    def collection_exists(self, nombre: str) -> bool:
        return nombre in self.collections

    def get_collections(self) -> CollectionsResponse:
        return CollectionsResponse(
            collections=[
                CollectionDescription(name=nombre)
                for nombre in self.collections
            ]
        )

    def get_collection(self, nombre: str) -> CollectionInfo:
        dimension = self.collections[nombre]["size"]
        return CollectionInfo(
            config=ConfigInfo(
                params=ParamsInfo(
                    vectors=VectoresInfo(size=dimension, distance="Cosine")
                )
            )
        )

    def create_collection(
        self, nombre: str, dimension: int, distance: str = "Cosine"
    ) -> None:
        self.collections[nombre] = {"size": dimension, "points": {}}

    def upsert(self, nombre: str, puntos: list[dict]) -> None:
        self.upsert_calls += 1
        destino = self.collections[nombre]["points"]
        for punto in puntos:
            destino[punto["id"]] = {
                "id": punto["id"],
                "vector": list(punto["vector"]),
                "payload": dict(punto["payload"]),
            }

    def scroll(
        self,
        nombre: str,
        filtro: dict | None = None,
        limite: int = 64,
        with_payload: bool = True,
        with_vector: bool = False,
    ) -> tuple[list[Punto], None]:
        if nombre not in self.collections:
            return [], None
        resultados: list[Punto] = []
        for punto in self.collections[nombre]["points"].values():
            if _coincide_filtro(punto["payload"], filtro):
                resultados.append(
                    Punto(
                        id=punto["id"],
                        payload=dict(punto["payload"])
                        if with_payload
                        else {},
                    )
                )
                if len(resultados) >= limite:
                    break
        return resultados, None

    def delete(self, nombre: str, filtro: dict) -> None:
        if nombre not in self.collections:
            return
        puntos = self.collections[nombre]["points"]
        eliminar = [
            identificador
            for identificador, punto in puntos.items()
            if _coincide_filtro(punto["payload"], filtro)
        ]
        for identificador in eliminar:
            del puntos[identificador]


@pytest.fixture
def entorno_rag(monkeypatch: pytest.MonkeyPatch):
    cliente = QdrantEnMemoria()
    llamadas_embedding: list[list[str]] = []

    def embeber_falso(
        textos: list[str],
        token: str | None = None,
        batch_size: int = 32,
    ) -> list[list[float]]:
        llamadas_embedding.append(list(textos))
        return [[0.1, 0.2, 0.3, 0.4] for _ in textos]

    monkeypatch.setattr(vector_store, "client", cliente)
    monkeypatch.setattr(
        vector_store, "obtener_modelo_embeddings", lambda: "fake-model"
    )
    monkeypatch.setattr(loader, "embeber_chunks", embeber_falso)
    monkeypatch.setattr(
        loader, "obtener_modelo_embeddings", lambda: "fake-model"
    )
    monkeypatch.setattr(loader, "validar_dimension", lambda vector: len(vector))
    return cliente, llamadas_embedding


def _puntos_de_actas(cliente: QdrantEnMemoria) -> list[dict]:
    puntos: list[dict] = []
    for coleccion, datos in cliente.collections.items():
        if coleccion.startswith("actas_desarrollo__"):
            puntos.extend(datos["points"].values())
    return puntos


def _configuracion_temporal(tmp_path: Path) -> Settings:
    """Configura BaseDocumental dentro de tmp_path para no escribir en disco real."""
    return Settings(
        _env_file=None,
        base_documental_dir=tmp_path / "BaseDocumental",
    )


def _carpeta_actas(tmp_path: Path) -> Path:
    origen = tmp_path / "Obsidian" / "Actas"
    origen.mkdir(parents=True, exist_ok=True)
    return origen


def test_sync_ingesta_acta_nueva_con_metadatos(tmp_path: Path, entorno_rag):
    cliente, llamadas = entorno_rag
    origen = _carpeta_actas(tmp_path)
    acta = origen / "Acta_knowIA_2026-12-16_09-00.md"
    acta.write_text(ACTA, encoding="utf-8")

    resumen = sync_obsidian_actas(origen, settings=_configuracion_temporal(tmp_path))

    assert resumen == ResumenSyncActas(procesadas=(acta.name,))
    assert len(llamadas) == 1
    assert cliente.upsert_calls >= 1
    copia = tmp_path / "BaseDocumental" / "desarrollo" / acta.name
    assert copia.read_text(encoding="utf-8") == ACTA

    coleccion = "actas_desarrollo__fake_model_4"
    assert coleccion in cliente.collections
    puntos = _puntos_de_actas(cliente)
    assert puntos
    hash_esperado = hashlib.sha256(ACTA.encode("utf-8")).hexdigest()
    for punto in puntos:
        payload = punto["payload"]
        assert payload["area_id"] == "actas_desarrollo"
        assert payload["area"] == "actas_desarrollo"
        assert payload["filename"] == acta.name
        assert payload["fuente"] == acta.name
        assert payload["content_hash"] == hash_esperado
        assert payload["hash"] == hash_esperado
        assert payload["proyecto"] == "knowIA"
        assert payload["fecha"] == "2026-12-16 09:00"
        assert payload["autores"] == ["Ana Perez", "Luis Gomez"]
        assert payload["ramas"] == ["feature/obsidian-sync"]
        assert payload["tipo"] == "acta-sesion"
        assert payload["embedding_model"] == "fake-model"
        assert payload["embedding_dim"] == 4


def test_sync_omite_acta_sin_cambios_sin_embeber(tmp_path: Path, entorno_rag):
    cliente, llamadas = entorno_rag
    origen = _carpeta_actas(tmp_path)
    configuracion = _configuracion_temporal(tmp_path)
    acta = origen / "Acta_knowIA_2026-12-16_09-00.md"
    acta.write_text(ACTA, encoding="utf-8")

    primera = sync_obsidian_actas(origen, settings=configuracion)
    assert primera.procesadas == (acta.name,)
    assert len(llamadas) == 1
    upserts_primera = cliente.upsert_calls
    puntos_primera = _puntos_de_actas(cliente)

    segunda = sync_obsidian_actas(origen, settings=configuracion)

    assert segunda.procesadas == ()
    assert segunda.omitidas == (acta.name,)
    assert segunda.fallidas == ()
    assert len(llamadas) == 1
    assert cliente.upsert_calls == upserts_primera
    assert _puntos_de_actas(cliente) == puntos_primera
    # La copia local se mantiene aunque el acta ya estuviera indexada.
    assert (
        tmp_path / "BaseDocumental" / "desarrollo" / acta.name
    ).read_text(encoding="utf-8") == ACTA


def test_sync_reindexa_acta_modificada_y_elimina_vectores_previos(
    tmp_path: Path, entorno_rag
):
    cliente, llamadas = entorno_rag
    origen = _carpeta_actas(tmp_path)
    configuracion = _configuracion_temporal(tmp_path)
    acta = origen / "Acta_knowIA_2026-12-16_09-00.md"
    acta.write_text(ACTA, encoding="utf-8")
    sync_obsidian_actas(origen, settings=configuracion)

    coleccion = "actas_desarrollo__fake_model_4"
    # Simula un vector huérfano de una indexación anterior del mismo archivo.
    cliente.collections[coleccion]["points"]["stale"] = {
        "id": "stale",
        "vector": [0.0, 0.0, 0.0, 0.0],
        "payload": {
            "filename": acta.name,
            "content_hash": "hash-anterior",
            "chunk_index": 0,
            "texto": "contenido anterior",
        },
    }

    acta_modificada = ACTA.replace(
        "Se implemento la sincronizacion de actas",
        "Se actualizo la sincronizacion de actas",
    )
    acta.write_text(acta_modificada, encoding="utf-8")
    resumen = sync_obsidian_actas(origen, settings=configuracion)

    assert resumen.procesadas == (acta.name,)
    assert len(llamadas) == 2
    assert (
        tmp_path / "BaseDocumental" / "desarrollo" / acta.name
    ).read_text(encoding="utf-8") == acta_modificada
    puntos = _puntos_de_actas(cliente)
    assert puntos
    assert all(punto["id"] != "stale" for punto in puntos)
    hash_nuevo = calcular_content_hash(acta_modificada)
    assert all(
        punto["payload"]["content_hash"] == hash_nuevo for punto in puntos
    )
    assert all(
        punto["payload"]["content_hash"] != "hash-anterior"
        for punto in puntos
    )


def test_sync_directorio_inexistente_no_falla(tmp_path: Path):
    resumen = sync_obsidian_actas(
        tmp_path / "no_existe", settings=_configuracion_temporal(tmp_path)
    )
    assert resumen == ResumenSyncActas()


def test_sync_directorio_sin_actas_no_falla(tmp_path: Path):
    resumen = sync_obsidian_actas(
        _carpeta_actas(tmp_path), settings=_configuracion_temporal(tmp_path)
    )
    assert resumen == ResumenSyncActas()
    assert not (tmp_path / "BaseDocumental").exists()


def test_sync_qdrant_no_disponible_copia_igualmente(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    origen = _carpeta_actas(tmp_path)
    (origen / "Acta.md").write_text(ACTA, encoding="utf-8")

    class QdrantCaido(QdrantEnMemoria):
        def get_collections(self):  # type: ignore[override]
            raise RuntimeError("Qdrant aun iniciando")

    monkeypatch.setattr(vector_store, "client", QdrantCaido())

    resumen = sync_obsidian_actas(origen, settings=_configuracion_temporal(tmp_path))

    assert resumen.procesadas == ()
    assert resumen.fallidas
    assert "Qdrant aun iniciando" in resumen.fallidas[0][1]
    copia = tmp_path / "BaseDocumental" / "desarrollo" / "Acta.md"
    assert copia.read_text(encoding="utf-8") == ACTA


def test_sync_con_actas_en_base_documental_no_copia_sobre_si_misma(
    tmp_path: Path,
    entorno_rag,
    monkeypatch: pytest.MonkeyPatch,
):
    cliente, llamadas = entorno_rag
    configuracion = _configuracion_temporal(tmp_path)
    origen = tmp_path / "BaseDocumental" / "desarrollo"
    origen.mkdir(parents=True)
    acta = origen / "Acta_knowIA_2026-12-16_09-00.md"
    acta.write_text(ACTA, encoding="utf-8")

    from app.services import obsidian_actas

    def no_copiar(*_args, **_kwargs):
        raise AssertionError("no debe copiar un acta que ya está en BaseDocumental")

    monkeypatch.setattr(obsidian_actas, "guardar_copia_markdown", no_copiar)

    resumen = sync_obsidian_actas(origen, settings=configuracion)

    assert resumen.procesadas == (acta.name,)
    assert len(llamadas) == 1
    assert cliente.upsert_calls >= 1
    assert acta.read_text(encoding="utf-8") == ACTA


def test_sync_continua_si_falla_copia_base_documental(
    tmp_path: Path,
    entorno_rag,
    monkeypatch: pytest.MonkeyPatch,
):
    cliente, llamadas = entorno_rag
    origen = _carpeta_actas(tmp_path)
    acta = origen / "Acta_knowIA_2026-12-16_09-00.md"
    acta.write_text(ACTA, encoding="utf-8")

    from app.services import obsidian_actas

    def fallar(_texto, _nombre, _area, **_kwargs):
        raise OSError("sin permisos")

    monkeypatch.setattr(obsidian_actas, "guardar_copia_markdown", fallar)

    resumen = sync_obsidian_actas(origen, settings=_configuracion_temporal(tmp_path))

    assert resumen.procesadas == (acta.name,)
    assert len(llamadas) == 1
    assert cliente.upsert_calls >= 1


def test_extraer_frontmatter_convierte_fechas_y_listas_a_json():
    metadatos = extraer_frontmatter(
        "---\n"
        "proyecto: knowIA\n"
        "fecha: 2026-12-16\n"
        "autores: [Ana, Luis]\n"
        "ramas:\n"
        "  - feature/a\n"
        "  - fix/b\n"
        "tipo: acta-sesion\n"
        "---\n"
        "# Acta\n"
    )
    assert metadatos["proyecto"] == "knowIA"
    assert metadatos["fecha"] == "2026-12-16"
    assert metadatos["autores"] == ["Ana", "Luis"]
    assert metadatos["ramas"] == ["feature/a", "fix/b"]
    assert metadatos["tipo"] == "acta-sesion"


def test_settings_obsidian_actas_dir_por_defecto_y_override(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    from app.core.settings import Settings

    monkeypatch.delenv("OBSIDIAN_ACTAS_DIR", raising=False)
    por_defecto = Settings(_env_file=None)
    assert por_defecto.obsidian_actas_dir == (
        Path.home() / "Obsidian_Dev_Logs" / "knowIA" / "Actas"
    )

    destino = tmp_path / "mis_actas"
    monkeypatch.setenv("OBSIDIAN_ACTAS_DIR", str(destino))
    personalizado = Settings(_env_file=None)
    assert personalizado.obsidian_actas_dir == destino


def test_lifespan_no_bloquea_arranque_por_sync_de_actas(
    monkeypatch: pytest.MonkeyPatch,
):
    import app.main as main
    from app.services import obsidian_actas

    class BootstrapFalso:
        async def inicializar(self) -> None:
            return None

    monkeypatch.setattr(
        main, "crear_startup_bootstrap_service", lambda: BootstrapFalso()
    )

    iniciada = threading.Event()
    liberar = threading.Event()

    def sync_lenta(*args, **kwargs) -> ResumenSyncActas:
        iniciada.set()
        liberar.wait(timeout=5)
        return ResumenSyncActas()

    monkeypatch.setattr(obsidian_actas, "sync_obsidian_actas", sync_lenta)

    async def escenario():
        inicio = time.perf_counter()
        async with main.lifespan(main.app):
            transcurrido = time.perf_counter() - inicio
            for _ in range(100):
                if iniciada.is_set():
                    break
                await asyncio.sleep(0.01)
            liberar.set()
            return transcurrido

    transcurrido = asyncio.run(escenario())

    assert iniciada.is_set()
    assert transcurrido < 0.5
