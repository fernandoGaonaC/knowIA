"""Cliente HTTP mínimo para Qdrant.

El proyecto solo necesita operaciones REST básicas sobre Qdrant, pero
``qdrant-client`` importa ``grpcio`` de forma obligatoria y su binario nativo
(``cygrpc``) no está firmado. En Windows con Smart App Control activo ese
binario se bloquea y el import tumba el arranque de la API.

Este módulo replica la superficie que usa el proyecto (síncrona y asíncrona)
hablando directamente con la API REST de Qdrant, sin dependencias nativas.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx


class QdrantRestError(RuntimeError):
    """Error devuelto por la API REST de Qdrant."""


@dataclass(frozen=True)
class VectoresInfo:
    """Configuración de un vector con nombre (o del vector por defecto)."""

    size: int
    distance: str


@dataclass(frozen=True)
class ConfigInfo:
    params: "ParamsInfo"


@dataclass(frozen=True)
class ParamsInfo:
    vectors: VectoresInfo | dict[str, VectoresInfo]


@dataclass(frozen=True)
class CollectionInfo:
    config: ConfigInfo


@dataclass(frozen=True)
class CollectionDescription:
    name: str


@dataclass(frozen=True)
class CollectionsResponse:
    collections: list[CollectionDescription]


@dataclass(frozen=True)
class Punto:
    """Punto recuperado: vector almacenado o resultado de una búsqueda."""

    id: str
    payload: dict[str, Any]
    score: float | None = None


@dataclass(frozen=True)
class QueryResponse:
    points: list[Punto]


def _cabeceras(api_key: str | None) -> dict[str, str]:
    return {"api-key": api_key} if api_key else {}


def _detalle_error(respuesta: httpx.Response) -> str:
    try:
        cuerpo = respuesta.json()
    except ValueError:
        return respuesta.text
    estado = cuerpo.get("status") if isinstance(cuerpo, dict) else None
    if isinstance(estado, dict) and estado.get("error"):
        return str(estado["error"])
    return respuesta.text


def _parsear_vectores(datos: dict[str, Any]) -> VectoresInfo | dict[str, VectoresInfo]:
    if "size" in datos:
        return VectoresInfo(
            size=int(datos["size"]),
            distance=str(datos.get("distance", "Cosine")),
        )
    return {
        nombre: VectoresInfo(
            size=int(configuracion["size"]),
            distance=str(configuracion.get("distance", "Cosine")),
        )
        for nombre, configuracion in datos.items()
    }


def _parsear_coleccion(resultado: dict[str, Any]) -> CollectionInfo:
    params = resultado.get("config", {}).get("params", {})
    return CollectionInfo(
        config=ConfigInfo(
            params=ParamsInfo(vectors=_parsear_vectores(params.get("vectors", {})))
        )
    )


def _parsear_punto(datos: dict[str, Any]) -> Punto:
    score = datos.get("score")
    return Punto(
        id=str(datos.get("id")),
        payload=datos.get("payload") or {},
        score=float(score) if score is not None else None,
    )


class QdrantRestClient:
    """Cliente síncrono sobre la API REST de Qdrant."""

    def __init__(
        self,
        url: str,
        api_key: str | None = None,
        timeout: float = 10.0,
    ) -> None:
        self._http = httpx.Client(
            base_url=url.rstrip("/"),
            headers=_cabeceras(api_key),
            timeout=timeout,
        )

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> "QdrantRestClient":
        return self

    def __exit__(self, *_excepcion: object) -> None:
        self.close()

    def _peticion(
        self,
        metodo: str,
        ruta: str,
        *,
        permitir_404: bool = False,
        **opciones: Any,
    ) -> Any:
        respuesta = self._http.request(metodo, ruta, **opciones)
        if permitir_404 and respuesta.status_code == 404:
            return None
        if respuesta.status_code >= 400:
            raise QdrantRestError(
                f"{metodo} {ruta} -> {respuesta.status_code}: "
                f"{_detalle_error(respuesta)}"
            )
        return respuesta.json().get("result")

    def collection_exists(self, nombre: str) -> bool:
        return (
            self._peticion(
                "GET", f"/collections/{nombre}", permitir_404=True
            )
            is not None
        )

    def get_collections(self) -> CollectionsResponse:
        resultado = self._peticion("GET", "/collections") or {}
        return CollectionsResponse(
            collections=[
                CollectionDescription(name=str(coleccion["name"]))
                for coleccion in resultado.get("collections", [])
            ]
        )

    def get_collection(self, nombre: str) -> CollectionInfo:
        resultado = self._peticion("GET", f"/collections/{nombre}") or {}
        return _parsear_coleccion(resultado)

    def create_collection(
        self,
        nombre: str,
        dimension: int,
        distance: str = "Cosine",
    ) -> None:
        self._peticion(
            "PUT",
            f"/collections/{nombre}",
            json={"vectors": {"size": dimension, "distance": distance}},
        )

    def upsert(self, nombre: str, puntos: list[dict[str, Any]]) -> None:
        self._peticion(
            "PUT",
            f"/collections/{nombre}/points",
            params={"wait": "true"},
            json={"points": puntos},
        )

    def scroll(
        self,
        nombre: str,
        filtro: dict[str, Any] | None = None,
        limite: int = 64,
        with_payload: bool = True,
        with_vector: bool = False,
    ) -> tuple[list[Punto], Any]:
        resultado = (
            self._peticion(
                "POST",
                f"/collections/{nombre}/points/scroll",
                json={
                    "filter": filtro,
                    "limit": limite,
                    "with_payload": with_payload,
                    "with_vector": with_vector,
                },
            )
            or {}
        )
        return (
            [_parsear_punto(punto) for punto in resultado.get("points", [])],
            resultado.get("next_page_offset"),
        )

    def query_points(
        self,
        nombre: str,
        vector: list[float],
        limite: int = 5,
        score_threshold: float | None = None,
    ) -> QueryResponse:
        cuerpo: dict[str, Any] = {
            "query": vector,
            "limit": limite,
            "with_payload": True,
        }
        if score_threshold is not None:
            cuerpo["score_threshold"] = score_threshold
        resultado = (
            self._peticion(
                "POST", f"/collections/{nombre}/points/query", json=cuerpo
            )
            or {}
        )
        return QueryResponse(
            points=[
                _parsear_punto(punto) for punto in resultado.get("points", [])
            ]
        )

    def delete(self, nombre: str, filtro: dict[str, Any]) -> None:
        self._peticion(
            "POST",
            f"/collections/{nombre}/points/delete",
            params={"wait": "true"},
            json={"filter": filtro},
        )

    def delete_collection(self, nombre: str) -> None:
        self._peticion("DELETE", f"/collections/{nombre}")


class AsyncQdrantRestClient:
    """Cliente asíncrono sobre la API REST de Qdrant."""

    def __init__(
        self,
        url: str,
        api_key: str | None = None,
        timeout: float = 10.0,
    ) -> None:
        self._http = httpx.AsyncClient(
            base_url=url.rstrip("/"),
            headers=_cabeceras(api_key),
            timeout=timeout,
        )

    async def close(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> "AsyncQdrantRestClient":
        return self

    async def __aexit__(self, *_excepcion: object) -> None:
        await self.close()

    async def _peticion(
        self,
        metodo: str,
        ruta: str,
        *,
        permitir_404: bool = False,
        **opciones: Any,
    ) -> Any:
        respuesta = await self._http.request(metodo, ruta, **opciones)
        if permitir_404 and respuesta.status_code == 404:
            return None
        if respuesta.status_code >= 400:
            raise QdrantRestError(
                f"{metodo} {ruta} -> {respuesta.status_code}: "
                f"{_detalle_error(respuesta)}"
            )
        return respuesta.json().get("result")

    async def collection_exists(self, nombre: str) -> bool:
        return (
            await self._peticion(
                "GET", f"/collections/{nombre}", permitir_404=True
            )
            is not None
        )

    async def get_collections(self) -> CollectionsResponse:
        resultado = await self._peticion("GET", "/collections") or {}
        return CollectionsResponse(
            collections=[
                CollectionDescription(name=str(coleccion["name"]))
                for coleccion in resultado.get("collections", [])
            ]
        )
