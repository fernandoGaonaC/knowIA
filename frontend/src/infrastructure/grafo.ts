import "server-only";

import type {
  NodoGrafo,
  PuntoResumen,
  RespuestaGrafo,
  ResumenColeccion,
} from "@/src/domain/colecciones";

import { obtenerColeccion, primerPunto, puntoPorId, vecinos } from "./qdrant";

const LIMITE_VECINOS = 10;

export class GrafoSinPuntosError extends Error {
  constructor(coleccion: string) {
    super(`La colección "${coleccion}" no tiene puntos para explorar.`);
    this.name = "GrafoSinPuntosError";
  }
}

export class PuntoNoEncontradoError extends Error {
  constructor(id: string) {
    super(`No se encontró el punto "${id}" en la colección.`);
    this.name = "PuntoNoEncontradoError";
  }
}

export class VectorNoEncontradoError extends Error {
  constructor(nombre: string) {
    super(`La colección no tiene un vector llamado "${nombre}".`);
    this.name = "VectorNoEncontradoError";
  }
}

export type GrafoConstruido = {
  resumen: ResumenColeccion;
  usando: string | undefined;
  grafo: RespuestaGrafo;
};

/**
 * Construye la vecindad de un punto (o del primero de la colección).
 * La usan tanto la página del grafo como el route handler.
 */
export async function construirGrafo(
  coleccion: string,
  idSolicitado: string | null,
  usandoSolicitado?: string | null,
): Promise<GrafoConstruido> {
  const resumen = await obtenerColeccion(coleccion);

  const elegido = usandoSolicitado?.trim() || null;
  if (elegido && !resumen.vectoresConNombre.includes(elegido)) {
    throw new VectorNoEncontradoError(elegido);
  }
  const usando =
    elegido ??
    (resumen.vectoresConNombre.length > 0
      ? resumen.vectoresConNombre[0]
      : undefined);

  const centro = idSolicitado
    ? await puntoPorId(coleccion, idSolicitado)
    : await primerPunto(coleccion);

  if (!centro) {
    if (idSolicitado) throw new PuntoNoEncontradoError(idSolicitado);
    throw new GrafoSinPuntosError(coleccion);
  }

  const cercanos = await vecinos(coleccion, centro.id, usando, LIMITE_VECINOS);
  const nodos: NodoGrafo[] = [
    aNodo(centro, 1),
    ...cercanos.map((punto) => aNodo(punto, punto.score)),
  ];
  const enlaces = cercanos.map((punto) => ({
    source: centro.id,
    target: String(punto.id),
    score: punto.score,
  }));

  return {
    resumen,
    usando,
    grafo: { centro: centro.id, nodos, enlaces },
  };
}

function aNodo(punto: PuntoResumen, score: number): NodoGrafo {
  return {
    id: String(punto.id),
    archivo: archivoDePayload(punto.payload),
    chunk: chunkDePayload(punto.payload),
    score: Number.isFinite(score) ? score : 0,
    texto: textoDePayload(punto.payload),
  };
}

function archivoDePayload(payload: Record<string, unknown>): string {
  const valor = payload.fuente;
  return typeof valor === "string" && valor.trim() ? valor : "Sin archivo";
}

function chunkDePayload(payload: Record<string, unknown>): number | null {
  const valor = payload.chunk_index;
  if (typeof valor === "number" && Number.isFinite(valor)) return valor;
  if (
    typeof valor === "string" &&
    valor.trim() &&
    Number.isFinite(Number(valor))
  ) {
    return Number(valor);
  }
  return null;
}

function textoDePayload(payload: Record<string, unknown>): string {
  const valor = payload.texto;
  return typeof valor === "string" ? valor.slice(0, 2_000) : "";
}
