import argparse
import asyncio
import json
import logging
from collections import defaultdict, deque
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from functools import wraps
from hashlib import sha256
from logging.handlers import RotatingFileHandler
from pathlib import Path
from statistics import mean
from threading import Lock
from time import perf_counter
from uuid import uuid4
from loguru import logger

ARCHIVO_METRICAS = Path(__file__).resolve().parents[2] / "logs" / "tiempos_consultas.jsonl"
ARCHIVO_METRICAS.parent.mkdir(parents=True, exist_ok=True)
_registro_actual = ContextVar("metricas_consulta", default=None)
_bloqueo_archivo = Lock()


def _guardar_registro(datos: dict):
    with _bloqueo_archivo:
        logger = logging.getLogger("knowia.metricas_consulta")
        if not logger.handlers:
            handler = RotatingFileHandler(
                ARCHIVO_METRICAS, maxBytes=1_048_576, backupCount=3,
                encoding="utf-8", delay=True,
            )
            handler.setFormatter(logging.Formatter("%(message)s"))
            logger.addHandler(handler)
            logger.setLevel(logging.INFO)
            logger.propagate = False
        logger.info(json.dumps(datos, ensure_ascii=True))


class RegistroConsulta:
    def __init__(self, session_id: str, modo: str):
        self.inicio = perf_counter()
        self.datos = {
            "consulta_id": str(uuid4()),
            "sesion": sha256(session_id.encode()).hexdigest()[:16],
            "fecha": datetime.now(timezone.utc).isoformat(),
            "modo": modo,
            "espera_sesion_ms": 0.0,
            "nodos": [],
        }
        self.bloqueo = Lock()
        self.finalizado = False

    def registrar_nodo(self, nombre: str, inicio: float, estado: str, resultado):
        fin = perf_counter()
        nodo = {
            "nodo": nombre,
            "inicio_ms": round((inicio - self.inicio) * 1000, 3),
            "fin_ms": round((fin - self.inicio) * 1000, 3),
            "duracion_ms": round((fin - inicio) * 1000, 3),
            "estado": estado,
        }
        with self.bloqueo:
            self.datos["nodos"].append(nodo)
            if isinstance(resultado, dict):
                for clave in ("tipo_respuesta", "necesita_rag", "es_proceso", "pide_diagrama"):
                    if clave in resultado:
                        self.datos[clave] = resultado[clave]
                if "chunks" in resultado:
                    self.datos["chunks"] = len(resultado["chunks"])

                logger.bind(agente="tiempo").info(
            "{} {} duracion_ms={:.3f}",
            nombre,
            estado.upper(),
            nodo["duracion_ms"],
        )    
               

    def finalizar(self, error: BaseException | None = None):
        with self.bloqueo:
            if self.finalizado:
                return
            self.finalizado = True
            self.datos["total_ms"] = round((perf_counter() - self.inicio) * 1000, 3)
            self.datos["estado"] = (
                "cancelada" if isinstance(error, (asyncio.CancelledError, GeneratorExit))
                else "error" if error is not None else "ok"
            )
            if error is not None:
                self.datos["tipo_error"] = type(error).__name__
            datos = {**self.datos, "nodos": list(self.datos["nodos"])}
        try:
            _guardar_registro(datos)
        except Exception:
            logger.bind(agente="tiempo").exception("No se pudieron guardar las métricas de la consulta.")
        logger.bind(agente="tiempo").info(
        "consulta={} estado={} total_ms={:.3f} espera_sesion_ms={:.3f}",
        datos["consulta_id"],
        datos["estado"],
         datos["total_ms"],
        datos["espera_sesion_ms"],
)



@contextmanager
def activar_registro(registro: RegistroConsulta):
    token = _registro_actual.set(registro)
    try:
        yield
    finally:
        _registro_actual.reset(token)


def medir_nodo(nombre: str):
    def decorar(funcion):
        @wraps(funcion)
        def ejecutar(*args, **kwargs):
            registro = _registro_actual.get()
            if registro is None:
                return funcion(*args, **kwargs)
            inicio = perf_counter()
            try:
                resultado = funcion(*args, **kwargs)
            except BaseException:
                registro.registrar_nodo(nombre, inicio, "error", None)
                raise
            registro.registrar_nodo(nombre, inicio, "ok", resultado)
            return resultado
        return ejecutar
    return decorar


def _estadisticas(valores: list[float]) -> dict:
    ordenados = sorted(valores)

    def percentil(fraccion):
        posicion = (len(ordenados) - 1) * fraccion
        inferior = int(posicion)
        superior = min(inferior + 1, len(ordenados) - 1)
        return ordenados[inferior] + (
            ordenados[superior] - ordenados[inferior]
        ) * (posicion - inferior)

    return {
        "cantidad": len(valores),
        "media_ms": round(mean(valores), 3),
        "p50_ms": round(percentil(0.5), 3),
        "p95_ms": round(percentil(0.95), 3),
        "max_ms": round(max(valores), 3),
    }


def analizar_ultimas_consultas(
    cantidad: int = 20, archivo: Path | None = None
) -> dict:
    if cantidad < 1:
        raise ValueError("La cantidad debe ser mayor que cero.")
    archivo = archivo or ARCHIVO_METRICAS
    registros = deque(maxlen=cantidad)
    omitidos = 0
    for ruta in [
        archivo.with_name(f"{archivo.name}.{indice}") for indice in (3, 2, 1)
    ] + [archivo]:
        if not ruta.exists():
            continue
        with ruta.open(encoding="utf-8") as origen:
            for linea in origen:
                try:
                    registro = json.loads(linea)
                    if not isinstance(registro, dict) or "total_ms" not in registro:
                        raise ValueError
                    registros.append(registro)
                except (ValueError, TypeError):
                    omitidos += 1
    exitosos = [r for r in registros if r["estado"] == "ok"]
    por_nodo = defaultdict(list)
    por_ruta = defaultdict(list)
    for registro in exitosos:
        ruta = registro.get("tipo_respuesta", "sin_clasificar")
        ruta += " / RAG" if registro.get("necesita_rag") else " / historial"
        if registro.get("es_proceso"):
            ruta += " / proceso"
        por_ruta[ruta].append(registro["total_ms"])
    for registro in registros:
        for nodo in registro.get("nodos", []):
            if nodo["estado"] == "ok":
                por_nodo[nodo["nodo"]].append(nodo["duracion_ms"])
    return {
        "consultas": len(registros),
        "exitosas": len(exitosos),
        "errores": sum(r["estado"] == "error" for r in registros),
        "canceladas": sum(r["estado"] == "cancelada" for r in registros),
        "lineas_omitidas": omitidos,
        "total": _estadisticas([r["total_ms"] for r in exitosos]) if exitosos else {},
        "espera_sesion": _estadisticas(
            [r["espera_sesion_ms"] for r in exitosos]
        ) if exitosos else {},
        "por_nodo": {n: _estadisticas(v) for n, v in por_nodo.items()},
        "por_ruta": {n: _estadisticas(v) for n, v in por_ruta.items()},
        "ultimas": list(registros),
    }


def main():
    parser = argparse.ArgumentParser(description="Tiempos de las últimas consultas RAG.")
    parser.add_argument("--ultimas", type=int, default=20)
    args = parser.parse_args()
    if args.ultimas < 1:
        parser.error("--ultimas debe ser mayor que cero")
    informe = analizar_ultimas_consultas(args.ultimas)
    print(
        f"Consultas: {informe['consultas']} | OK: {informe['exitosas']} | "
        f"Errores: {informe['errores']} | Canceladas: {informe['canceladas']}"
    )
    if not informe["consultas"]:
        print("No hay mediciones. Ejecuta consultas después de reiniciar el backend.")
        return
    filas = {
        **({"TOTAL SERVICIO": informe["total"]} if informe["total"] else {}),
        **({"ESPERA SESION": informe["espera_sesion"]} if informe["espera_sesion"] else {}),
        **{f"NODO {n}": v for n, v in informe["por_nodo"].items()},
        **{f"RUTA {n}": v for n, v in informe["por_ruta"].items()},
    }
    print(f"{'Medición':<40} {'N':>5} {'Media ms':>12} {'P50 ms':>12} {'P95 ms':>12} {'Máx ms':>12}")
    for nombre, valores in filas.items():
        print(
            f"{nombre:<40} {valores['cantidad']:>5} "
            f"{valores['media_ms']:>12.3f} {valores['p50_ms']:>12.3f} "
            f"{valores['p95_ms']:>12.3f} {valores['max_ms']:>12.3f}"
        )
    print("Los nodos pueden solaparse si el grafo los ejecuta en paralelo: no sumes sus tiempos como latencia total.")
    print("El total mide el servicio hasta preparar la respuesta, no el renderizado frontend.")


if __name__ == "__main__":
    main()
