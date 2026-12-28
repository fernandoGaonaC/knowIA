import type { PuntoResumen } from "./colecciones";

/** Campos del payload relevantes para agrupar chunks en documentos. */
export const CAMPOS_DOCUMENTO = {
  id: "documento_id",
  fuente: "fuente",
  archivo: "filename",
  chunk: "chunk_index",
  area: "area_id",
  texto: "texto",
} as const;

/** Campo del payload usado para identificar todos los chunks de un documento. */
export type CriterioDocumento =
  | "documento_id"
  | "fuente"
  | "filename"
  | "punto";

/** Referencia serializable para borrar un documento (y todos sus chunks). */
export type ReferenciaDocumento = {
  coleccion: string;
  criterio: CriterioDocumento;
  valor: string;
  /** Obligatorio cuando `criterio === "punto"`. */
  ids?: string[];
};

export type DocumentoIndexado = {
  clave: string;
  coleccion: string;
  nombre: string;
  documentoId: string | null;
  area: string | null;
  criterio: CriterioDocumento;
  valor: string;
  chunks: number;
  ids: string[];
  primerChunk: number | null;
  ultimoChunk: number | null;
  vistaPrevia: string | null;
};

export type ResultadoDocumentos = {
  documentos: DocumentoIndexado[];
  totalPuntos: number;
  /** True si la colección tiene más puntos del límite escaneado. */
  truncado: boolean;
};

export type ResultadoEliminacion = {
  eliminados: number;
};

export interface DocumentosVectorialesRepository {
  escanear(coleccion: string): Promise<{ puntos: PuntoResumen[]; truncado: boolean }>;
  eliminar(referencia: ReferenciaDocumento): Promise<ResultadoEliminacion>;
}
