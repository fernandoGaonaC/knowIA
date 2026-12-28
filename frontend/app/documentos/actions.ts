"use server";

import { revalidatePath } from "next/cache";

import { gestionarDocumentos } from "@/src/composition-servidor";
import type {
  ReferenciaDocumento,
  ResultadoEliminacion,
} from "@/src/domain/documentos-indexados";
import { haySesion } from "@/src/infrastructure/session";

export type ResultadoEliminar =
  | ({ ok: true } & ResultadoEliminacion)
  | { ok: false; error: string };

export async function eliminarDocumentoAccion(
  referencia: ReferenciaDocumento,
): Promise<ResultadoEliminar> {
  let autenticado: boolean;
  try {
    autenticado = await haySesion();
  } catch {
    return { ok: false, error: "No se pudo verificar la sesión." };
  }
  if (!autenticado) {
    return { ok: false, error: "No autorizado. Inicia sesión para eliminar documentos." };
  }

  try {
    const resultado = await gestionarDocumentos.eliminar(referencia);
    revalidatePath("/documentos");
    revalidatePath("/collections");
    revalidatePath(`/collections/${encodeURIComponent(referencia.coleccion)}`);
    return { ok: true, ...resultado };
  } catch (error) {
    return {
      ok: false,
      error:
        error instanceof Error && error.message
          ? error.message
          : "No se pudo eliminar el documento de Qdrant.",
    };
  }
}
