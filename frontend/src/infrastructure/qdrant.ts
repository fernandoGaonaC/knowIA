import "server-only";

import { QdrantClient, type Schemas } from "@qdrant/js-client-rest";

import {
  CAMPOS_PAYLOAD,
  type ConteoArchivo,
  type PaginaPuntos,
  type PuntoResumen,
  type ResumenColeccion,
} from "@/src/domain/colecciones";
import type {
  DocumentosVectorialesRepository,
  ReferenciaDocumento,
  ResultadoEliminacion,
} from "@/src/domain/documentos-indexados";

const QDRANT_URL = (process.env.QDRANT_URL ?? "http://localhost:6333").replace(
  /\/+$/,
  "",
);
const QDRANT_API_KEY = process.env.QDRANT_API_KEY?.trim() || undefined;
const QDRANT_TIMEOUT_MS = 15_000;
const MAX_VECINOS = 50;
const MAX_PAGINAS_CONEO = 100;
const TAMANO_PAGINA_DOCUMENTOS = 256;
const MAX_PUNTOS_DOCUMENTOS = 50_000;
const MAX_PAGINAS_DOCUMENTOS = Math.ceil(
  MAX_PUNTOS_DOCUMENTOS / TAMANO_PAGINA_DOCUMENTOS,
);

const NOMBRE_COLECCION = /^[A-Za-z0-9][A-Za-z0-9._-]{0,199}$/;

export class QdrantError extends Error {
  readonly causa: unknown;

  constructor(message: string, causa?: unknown) {
    super(message);
    this.name = "QdrantError";
    this.causa = causa;
  }
}

let cliente: QdrantClient | null = null;

function qdrant(): QdrantClient {
  if (!cliente) {
    try {
      cliente = new QdrantClient({
        url: QDRANT_URL,
        apiKey: QDRANT_API_KEY,
        timeout: QDRANT_TIMEOUT_MS,
        checkCompatibility: false,
      });
    } catch (error) {
      throw new QdrantError(
        `La configuración de Qdrant no es válida (${QDRANT_URL}).`,
        error,
      );
    }
  }
  return cliente;
}

export function nombreColeccionValido(nombre: string): boolean {
  return NOMBRE_COLECCION.test(nombre);
}

/** Qdrant acepta UUID o entero sin signo; conservamos el tipo original. */
export function normalizarIdPunto(id: string): string | number {
  if (/^\d{1,20}$/.test(id)) {
    const numero = Number(id);
    if (Number.isSafeInteger(numero) && numero >= 0) return numero;
  }
  return id;
}

function esErrorDeConexion(error: unknown): boolean {
  const texto =
    error instanceof Error ? `${error.name}: ${error.message}` : String(error);
  return /fetch failed|ECONNREFUSED|ECONNRESET|ENOTFOUND|EAI_AGAIN|network|timed? ?out|aborted/i.test(
    texto,
  );
}

async function ejecutar<T>(operacion: () => Promise<T>): Promise<T> {
  try {
    return await operacion();
  } catch (error) {
    const detalle =
      error instanceof Error ? error.message : "error desconocido";
    throw new QdrantError(
      `No se pudo consultar Qdrant en ${QDRANT_URL}: ${detalle}`,
      error,
    );
  }
}

type PuntoCrudo = {
  id: string | number;
  payload?: Record<string, unknown> | null;
  score?: number | null;
};

function aPunto(punto: PuntoCrudo): PuntoResumen {
  return {
    id: String(punto.id),
    payload: punto.payload ?? {},
  };
}

export type PuntoVecino = PuntoResumen & { score: number };

function aVecino(punto: PuntoCrudo): PuntoVecino {
  return {
    ...aPunto(punto),
    score: typeof punto.score === "number" ? punto.score : 0,
  };
}

function describirVectores(
  config: Schemas["VectorsConfig"] | undefined,
): Pick<ResumenColeccion, "dimensiones" | "vectoresConNombre" | "distancia"> {
  if (!config) {
    return { dimensiones: [], vectoresConNombre: [], distancia: null };
  }
  if (typeof (config as Schemas["VectorParams"]).size === "number") {
    const unico = config as Schemas["VectorParams"];
    return {
      dimensiones: [unico.size],
      vectoresConNombre: [],
      distancia: unico.distance,
    };
  }
  const nombrados = config as Record<string, Schemas["VectorParams"] | undefined>;
  const nombres = Object.entries(nombrados)
    .filter(([, valor]) => Boolean(valor))
    .map(([nombre]) => nombre);
  const dimensiones = [
    ...new Set(
      nombres
        .map((nombre) => nombrados[nombre]?.size)
        .filter((size): size is number => typeof size === "number"),
    ),
  ];
  const distancia = nombres.length
    ? (nombrados[nombres[0]]?.distance ?? null)
    : null;
  return { dimensiones, vectoresConNombre: nombres, distancia };
}

function resumenDesdeInfo(
  nombre: string,
  info: Schemas["CollectionInfo"],
): ResumenColeccion {
  const vectores = describirVectores(info.config.params.vectors);
  const estadoOptimizador = info.optimizer_status;
  const errorOptimizador =
    typeof estadoOptimizador === "object" &&
    estadoOptimizador !== null &&
    "error" in estadoOptimizador
      ? String(estadoOptimizador.error)
      : null;

  return {
    nombre,
    puntos: info.points_count ?? 0,
    vectoresIndexados: info.indexed_vectors_count ?? 0,
    estado: info.status,
    errorOptimizador,
    ...vectores,
  };
}

function ordenarConteos(conteos: ConteoArchivo[]): ConteoArchivo[] {
  return conteos.sort(
    (a, b) =>
      b.cantidad - a.cantidad || a.archivo.localeCompare(b.archivo, "es"),
  );
}

export async function listarColecciones(): Promise<ResumenColeccion[]> {
  const { collections } = await ejecutar(() => qdrant().getCollections());
  return Promise.all(
    collections.map(async (coleccion) => {
      const info = await ejecutar(() =>
        qdrant().getCollection(coleccion.name),
      );
      return resumenDesdeInfo(coleccion.name, info);
    }),
  );
}

export async function coleccionExiste(nombre: string): Promise<boolean> {
  const respuesta = await ejecutar(() => qdrant().collectionExists(nombre));
  return respuesta.exists;
}

export async function obtenerColeccion(
  nombre: string,
): Promise<ResumenColeccion> {
  const info = await ejecutar(() => qdrant().getCollection(nombre));
  return resumenDesdeInfo(nombre, info);
}

export async function contarPorArchivo(
  nombre: string,
  campo: string = CAMPOS_PAYLOAD.archivo,
): Promise<ConteoArchivo[]> {
  try {
    const respuesta = await ejecutar(() =>
      qdrant().facet(nombre, { key: campo, limit: 1_000, exact: false }),
    );
    return ordenarConteos(
      respuesta.hits.map((hit) => ({
        archivo: String(hit.value),
        cantidad: hit.count,
      })),
    );
  } catch (error) {
    // Facet requiere índice de payload en algunas versiones; si falla,
    // contamos con scroll paginado para no perder la vista.
    if (error instanceof QdrantError && esErrorDeConexion(error.causa)) {
      throw error;
    }
    return contarPorArchivoConScroll(nombre, campo);
  }
}

async function contarPorArchivoConScroll(
  nombre: string,
  campo: string,
): Promise<ConteoArchivo[]> {
  const conteos = new Map<string, number>();
  let offset: string | number | undefined;

  for (let pagina = 0; pagina < MAX_PAGINAS_CONEO; pagina += 1) {
    const resultado = await ejecutar(() =>
      qdrant().scroll(nombre, {
        limit: 256,
        offset,
        with_payload: [campo],
        with_vector: false,
      }),
    );

    for (const punto of resultado.points) {
      const valor = punto.payload?.[campo];
      const archivo =
        typeof valor === "string" && valor.trim() ? valor : "Sin archivo";
      conteos.set(archivo, (conteos.get(archivo) ?? 0) + 1);
    }

    const siguiente = resultado.next_page_offset ?? undefined;
    if (
      siguiente === undefined ||
      siguiente === null ||
      typeof siguiente === "object"
    ) {
      break;
    }
    offset = siguiente;
  }

  return ordenarConteos(
    [...conteos.entries()].map(([archivo, cantidad]) => ({
      archivo,
      cantidad,
    })),
  );
}

export async function listarPuntos(
  nombre: string,
  opciones: { archivo?: string; offset?: string; limite?: number } = {},
): Promise<PaginaPuntos> {
  const limite = Math.min(Math.max(opciones.limite ?? 20, 1), 100);
  const filtro: Schemas["Filter"] | undefined = opciones.archivo
    ? {
        must: [
          {
            key: CAMPOS_PAYLOAD.archivo,
            match: { value: opciones.archivo },
          },
        ],
      }
    : undefined;

  const resultado = await ejecutar(() =>
    qdrant().scroll(nombre, {
      limit: limite,
      offset: opciones.offset
        ? normalizarIdPunto(opciones.offset)
        : undefined,
      filter: filtro,
      with_payload: true,
      with_vector: false,
    }),
  );

  return {
    puntos: resultado.points.map(aPunto),
    siguienteOffset:
      resultado.next_page_offset === null ||
      resultado.next_page_offset === undefined
        ? null
        : String(resultado.next_page_offset),
  };
}

export async function primerPunto(
  nombre: string,
): Promise<PuntoResumen | null> {
  const resultado = await ejecutar(() =>
    qdrant().scroll(nombre, {
      limit: 1,
      with_payload: true,
      with_vector: false,
    }),
  );
  const primero = resultado.points[0];
  return primero ? aPunto(primero) : null;
}

export async function puntoPorId(
  nombre: string,
  id: string,
): Promise<PuntoResumen | null> {
  const resultado = await ejecutar(() =>
    qdrant().retrieve(nombre, {
      ids: [normalizarIdPunto(id)],
      with_payload: true,
      with_vector: false,
    }),
  );
  const primero = resultado[0];
  return primero ? aPunto(primero) : null;
}

async function recomendarLegado(
  nombre: string,
  id: string | number,
  usando: string | undefined,
  limite: number,
): Promise<PuntoCrudo[]> {
  const cuerpo = {
    positive: [id],
    limit: limite,
    with_payload: true,
    with_vector: false,
    ...(usando ? { using: usando } : {}),
  };

  let respuesta: Response;
  try {
    respuesta = await fetch(
      `${QDRANT_URL}/collections/${encodeURIComponent(nombre)}/points/recommend`,
      {
        method: "POST",
        headers: {
          "content-type": "application/json",
          ...(QDRANT_API_KEY ? { "api-key": QDRANT_API_KEY } : {}),
        },
        body: JSON.stringify(cuerpo),
        cache: "no-store",
        signal: AbortSignal.timeout(QDRANT_TIMEOUT_MS),
      },
    );
  } catch (error) {
    throw new QdrantError(
      `No se pudo consultar Qdrant en ${QDRANT_URL}.`,
      error,
    );
  }

  if (!respuesta.ok) {
    throw new QdrantError(
      `Qdrant respondió ${respuesta.status} al buscar vecinos de '${String(id)}'.`,
    );
  }

  const datos = (await respuesta.json()) as { result?: PuntoCrudo[] };
  return datos.result ?? [];
}

/**
 * Vecinos más cercanos de un punto. Usa la API `query` (Qdrant >= 1.10) y
 * recurre al endpoint `recommend` si el servidor es anterior.
 */
export async function vecinos(
  nombre: string,
  id: string,
  usando: string | undefined,
  limite = 10,
): Promise<PuntoVecino[]> {
  const cantidad = Math.min(Math.max(limite, 1), MAX_VECINOS);
  const idNormalizado = normalizarIdPunto(id);

  try {
    const respuesta = await ejecutar(() =>
      qdrant().query(nombre, {
        query: idNormalizado,
        limit: cantidad + 1,
        using: usando,
        with_payload: true,
        with_vector: false,
      }),
    );
    return respuesta.points
      .filter((punto) => String(punto.id) !== String(idNormalizado))
      .map(aVecino)
      .slice(0, cantidad);
  } catch (error) {
    if (error instanceof QdrantError && esErrorDeConexion(error.causa)) {
      throw error;
    }
    const respaldo = await recomendarLegado(
      nombre,
      idNormalizado,
      usando,
      cantidad + 1,
    );
    return respaldo
      .filter((punto) => String(punto.id) !== String(idNormalizado))
      .map(aVecino)
      .slice(0, cantidad);
  }
}

/** Recorre todos los puntos de una colección (sin vectores) para agruparlos en documentos. */
async function escanearColeccion(
  coleccion: string,
): Promise<{ puntos: PuntoResumen[]; truncado: boolean }> {
  if (!(await coleccionExiste(coleccion))) {
    return { puntos: [], truncado: false };
  }

  const puntos: PuntoResumen[] = [];
  let offset: string | number | undefined;
  let truncado = false;

  for (let pagina = 0; pagina < MAX_PAGINAS_DOCUMENTOS; pagina += 1) {
    const resultado = await ejecutar(() =>
      qdrant().scroll(coleccion, {
        limit: TAMANO_PAGINA_DOCUMENTOS,
        offset,
        with_payload: true,
        with_vector: false,
      }),
    );

    for (const punto of resultado.points) {
      puntos.push(aPunto(punto));
    }

    const siguiente = resultado.next_page_offset;
    if (
      siguiente === null ||
      siguiente === undefined ||
      typeof siguiente === "object"
    ) {
      break;
    }
    if (puntos.length >= MAX_PUNTOS_DOCUMENTOS) {
      truncado = true;
      break;
    }
    offset = normalizarIdPunto(String(siguiente));
  }

  return { puntos, truncado };
}

/**
 * Elimina de Qdrant todos los chunks de un documento.
 * Si el documento tiene `documento_id` (o `fuente`/`filename`), borra por filtro
 * para incluir cualquier chunk que se haya indexado desde el último listado.
 */
async function eliminarDocumento(
  referencia: ReferenciaDocumento,
): Promise<ResultadoEliminacion> {
  const { coleccion, criterio, valor } = referencia;
  const filtro: Schemas["Filter"] | undefined =
    criterio === "punto"
      ? undefined
      : { must: [{ key: criterio, match: { value: valor } }] };
  const ids =
    criterio === "punto"
      ? (referencia.ids ?? [valor]).map(normalizarIdPunto)
      : undefined;

  const eliminados = filtro
    ? (await ejecutar(() => qdrant().count(coleccion, { filter: filtro, exact: true })))
        .count
    : (ids?.length ?? 0);

  const selector: Schemas["PointsSelector"] = filtro
    ? { filter: filtro }
    : { points: ids ?? [] };

  await ejecutar(() =>
    qdrant().delete(coleccion, { ...selector, wait: true }),
  );

  return { eliminados };
}

export const qdrantDocumentos: DocumentosVectorialesRepository = {
  escanear: escanearColeccion,
  eliminar: eliminarDocumento,
};
