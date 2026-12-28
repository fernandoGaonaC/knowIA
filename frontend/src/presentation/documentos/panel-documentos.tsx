import Link from "next/link";

import { gestionarDocumentos } from "@/src/composition-servidor";
import { listarColecciones } from "@/src/infrastructure/qdrant";
import {
  EstadoVacio,
  TarjetaError,
  mensajeError,
} from "@/src/presentation/colecciones/ui";
import { formatearNumero } from "@/src/presentation/colecciones/formato";
import { ListaDocumentos } from "./lista-documentos";

export async function PanelDocumentos({
  coleccion,
}: {
  coleccion?: string | null;
}) {
  let colecciones: string[];
  try {
    colecciones = (await listarColecciones()).map((item) => item.nombre);
  } catch (error) {
    return (
      <TarjetaError
        mensaje="No se pudo consultar Qdrant."
        detalle={mensajeError(error)}
        volverHref="/documentos"
      />
    );
  }

  if (colecciones.length === 0) {
    return (
      <EstadoVacio
        titulo="Todavía no hay documentos en Qdrant"
        descripcion="Sube un documento o ejecuta la ingesta del backend para poblar la base vectorial."
      />
    );
  }

  const seleccionada =
    coleccion && colecciones.includes(coleccion) ? coleccion : null;
  const objetivo = seleccionada ? [seleccionada] : colecciones;

  let resultados: Awaited<ReturnType<typeof gestionarDocumentos.listar>>[];
  try {
    resultados = await Promise.all(
      objetivo.map((nombre) => gestionarDocumentos.listar(nombre)),
    );
  } catch (error) {
    return (
      <TarjetaError
        mensaje="No se pudieron cargar los documentos indexados."
        detalle={mensajeError(error)}
        volverHref="/documentos"
      />
    );
  }

  const documentos = resultados.flatMap((resultado) => resultado.documentos);
  const totalPuntos = resultados.reduce(
    (total, resultado) => total + resultado.totalPuntos,
    0,
  );
  const truncado = resultados.some((resultado) => resultado.truncado);

  return (
    <section className="mt-10 rounded-card border border-line bg-surface p-5 shadow-card sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-brand-900">
            Documentos en Qdrant
          </h2>
          <p className="mt-1 text-sm text-ink-muted">
            Cada documento agrupa todos sus fragmentos, tenga uno o muchos chunks.
            Al eliminarlo se retiran todos sus chunks de la base vectorial.
          </p>
          <p className="mt-2 text-xs text-ink-subtle">
            {formatearNumero(documentos.length)} documentos ·{" "}
            {formatearNumero(totalPuntos)} fragmentos indexados
          </p>
        </div>

        <form method="get" action="/documentos" className="flex flex-wrap items-end gap-2">
          <label className="flex flex-col gap-1 text-xs font-medium text-ink-muted">
            Colección
            <select
              name="coleccion"
              defaultValue={seleccionada ?? ""}
              className="min-w-[14rem] rounded-lg border border-line-strong bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-600/15"
            >
              <option value="">Todas las colecciones</option>
              {colecciones.map((nombre) => (
                <option key={nombre} value={nombre}>
                  {nombre}
                </option>
              ))}
            </select>
          </label>
          <button
            type="submit"
            className="rounded-lg border border-brand-200 bg-brand-50 px-3 py-2 text-sm font-medium text-brand-800 transition-colors hover:bg-brand-100"
          >
            Filtrar
          </button>
          {seleccionada && (
            <Link
              href="/documentos"
              className="px-2 py-2 text-sm font-medium text-ink-muted hover:text-brand-800"
            >
              Todas
            </Link>
          )}
        </form>
      </div>

      <div className="mt-5">
        <ListaDocumentos
          documentos={documentos}
          coleccionFiltro={seleccionada ?? undefined}
          truncado={truncado}
        />
      </div>
    </section>
  );
}
