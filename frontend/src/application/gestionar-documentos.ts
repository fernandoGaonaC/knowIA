import type { PuntoResumen } from "@/src/domain/colecciones";
import {
  CAMPOS_DOCUMENTO,
  type CriterioDocumento,
  type DocumentoIndexado,
  type DocumentosVectorialesRepository,
  type ReferenciaDocumento,
  type ResultadoDocumentos,
  type ResultadoEliminacion,
} from "@/src/domain/documentos-indexados";

const NOMBRE_COLECCION = /^[A-Za-z0-9][A-Za-z0-9._-]{0,199}$/;
const CRITERIOS_VALIDOS: ReadonlySet<CriterioDocumento> = new Set([
  "documento_id",
  "fuente",
  "filename",
  "punto",
]);
const LONGITUD_MAXIMA_VALOR = 1024;
const MAX_IDS_PUNTO = 1_000;

function texto(payload: Record<string, unknown>, campo: string): string | null {
  const valor = payload[campo];
  return typeof valor === "string" && valor.trim() ? valor.trim() : null;
}

function numero(payload: Record<string, unknown>, campo: string): number | null {
  const valor = payload[campo];
  if (typeof valor === "number" && Number.isFinite(valor)) return valor;
  if (typeof valor === "string" && valor.trim()) {
    const convertido = Number(valor);
    if (Number.isFinite(convertido)) return convertido;
  }
  return null;
}

/**
 * Agrupa los puntos de una colección en documentos lógicos:
 * 1. Por `documento_id` (criterio que escribe el pipeline RAG).
 * 2. Por `fuente` o `filename` si el punto no tiene `documento_id`.
 * 3. Como documento independiente si no tiene ninguno de esos campos.
 *
 * Así un documento aparece una sola vez tenga uno o muchos chunks.
 */
export function agruparPuntosEnDocumentos(
  coleccion: string,
  puntos: PuntoResumen[],
): DocumentoIndexado[] {
  const grupos = new Map<string, DocumentoIndexado>();

  for (const punto of puntos) {
    const documentoId = texto(punto.payload, CAMPOS_DOCUMENTO.id);
    const campoFuente = texto(punto.payload, CAMPOS_DOCUMENTO.fuente)
      ? CAMPOS_DOCUMENTO.fuente
      : texto(punto.payload, CAMPOS_DOCUMENTO.archivo)
        ? CAMPOS_DOCUMENTO.archivo
        : null;
    const valorFuente = campoFuente ? texto(punto.payload, campoFuente) : null;
    const area = texto(punto.payload, CAMPOS_DOCUMENTO.area);
    const chunk = numero(punto.payload, CAMPOS_DOCUMENTO.chunk);
    const textoChunk = texto(punto.payload, CAMPOS_DOCUMENTO.texto);

    let criterio: CriterioDocumento;
    let valor: string;
    let clave: string;
    let nombre: string;

    if (documentoId) {
      criterio = CAMPOS_DOCUMENTO.id;
      valor = documentoId;
      clave = `${criterio}:${valor}`;
      nombre = valorFuente ?? documentoId;
    } else if (campoFuente && valorFuente) {
      criterio = campoFuente;
      valor = valorFuente;
      clave = `${criterio}:${valor}`;
      nombre = valorFuente;
    } else {
      criterio = "punto";
      valor = punto.id;
      clave = `punto:${valor}`;
      nombre = `Punto #${punto.id}`;
    }

    const existente = grupos.get(clave);
    if (!existente) {
      grupos.set(clave, {
        clave,
        coleccion,
        nombre,
        documentoId,
        area,
        criterio,
        valor,
        chunks: 1,
        ids: [punto.id],
        primerChunk: chunk,
        ultimoChunk: chunk,
        vistaPrevia: textoChunk ? textoChunk.slice(0, 160) : null,
      });
      continue;
    }

    existente.chunks += 1;
    existente.ids.push(punto.id);
    if (!existente.documentoId && documentoId) existente.documentoId = documentoId;
    if (!existente.area && area) existente.area = area;
    if (!existente.vistaPrevia && textoChunk) {
      existente.vistaPrevia = textoChunk.slice(0, 160);
    }
    if (chunk !== null) {
      existente.primerChunk =
        existente.primerChunk === null
          ? chunk
          : Math.min(existente.primerChunk, chunk);
      existente.ultimoChunk =
        existente.ultimoChunk === null
          ? chunk
          : Math.max(existente.ultimoChunk, chunk);
    }
  }

  return [...grupos.values()].sort(
    (a, b) =>
      a.nombre.localeCompare(b.nombre, "es") ||
      a.coleccion.localeCompare(b.coleccion, "es") ||
      a.valor.localeCompare(b.valor, "es"),
  );
}

function validarColeccion(coleccion: string): void {
  if (!NOMBRE_COLECCION.test(coleccion)) {
    throw new Error("El nombre de la colección no es válido.");
  }
}

function validarReferencia(referencia: ReferenciaDocumento): void {
  validarColeccion(referencia.coleccion);
  if (!CRITERIOS_VALIDOS.has(referencia.criterio)) {
    throw new Error("El criterio de eliminación no es válido.");
  }
  if (
    !referencia.valor ||
    referencia.valor.length > LONGITUD_MAXIMA_VALOR
  ) {
    throw new Error("El identificador del documento no es válido.");
  }
  if (referencia.criterio === "punto") {
    const ids = referencia.ids ?? [];
    if (ids.length === 0 || ids.length > MAX_IDS_PUNTO) {
      throw new Error("La lista de fragmentos a eliminar no es válida.");
    }
  }
}

export function crearGestionDocumentos(repositorio: DocumentosVectorialesRepository) {
  return {
    async listar(coleccion: string): Promise<ResultadoDocumentos> {
      validarColeccion(coleccion);
      const { puntos, truncado } = await repositorio.escanear(coleccion);
      return {
        documentos: agruparPuntosEnDocumentos(coleccion, puntos),
        totalPuntos: puntos.length,
        truncado,
      };
    },

    async eliminar(referencia: ReferenciaDocumento): Promise<ResultadoEliminacion> {
      validarReferencia(referencia);
      return repositorio.eliminar(referencia);
    },
  };
}
