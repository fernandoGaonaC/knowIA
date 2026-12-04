import {
  GrafoSinPuntosError,
  PuntoNoEncontradoError,
  VectorNoEncontradoError,
  construirGrafo,
} from "@/src/infrastructure/grafo";
import { coleccionExiste, nombreColeccionValido } from "@/src/infrastructure/qdrant";
import { haySesion } from "@/src/infrastructure/session";

const ID_VALIDO = /^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/;

function json(cuerpo: unknown, estado = 200): Response {
  return Response.json(cuerpo, {
    status: estado,
    headers: { "cache-control": "no-store" },
  });
}

function error(mensaje: string, estado: number): Response {
  return json({ error: mensaje }, estado);
}

export async function GET(request: Request): Promise<Response> {
  let autenticado: boolean;
  try {
    autenticado = await haySesion();
  } catch {
    return error("No se pudo verificar la sesión.", 503);
  }
  if (!autenticado) return error("No autorizado.", 401);

  const url = new URL(request.url);
  const coleccion = url.searchParams.get("collection")?.trim() ?? "";
  const idSolicitado = url.searchParams.get("id")?.trim() || null;
  const usando = url.searchParams.get("usando")?.trim() || null;

  if (!coleccion) {
    return error("Falta el parámetro 'collection'.", 400);
  }
  if (!nombreColeccionValido(coleccion)) {
    return error("El nombre de la colección no es válido.", 400);
  }
  if (idSolicitado && !ID_VALIDO.test(idSolicitado)) {
    return error("El identificador del punto no es válido.", 400);
  }

  try {
    if (!(await coleccionExiste(coleccion))) {
      return error(`La colección "${coleccion}" no existe.`, 404);
    }
    const { grafo } = await construirGrafo(coleccion, idSolicitado, usando);
    return json(grafo);
  } catch (fallo) {
    if (fallo instanceof PuntoNoEncontradoError) {
      return error(fallo.message, 404);
    }
    if (fallo instanceof GrafoSinPuntosError) {
      return error(fallo.message, 404);
    }
    if (fallo instanceof VectorNoEncontradoError) {
      return error(fallo.message, 400);
    }
    const detalle =
      fallo instanceof Error && fallo.message
        ? fallo.message
        : "error desconocido";
    return error(`No se pudo construir el grafo: ${detalle}`, 500);
  }
}
