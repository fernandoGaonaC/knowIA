import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { Suspense } from "react";

import { listarColecciones } from "@/src/infrastructure/qdrant";
import { haySesion } from "@/src/infrastructure/session";
import {
  CargandoPanel,
  EstadoVacio,
  InsigniaEstado,
  TarjetaError,
  mensajeError,
} from "@/src/presentation/colecciones/ui";
import { formatearNumero } from "@/src/presentation/colecciones/formato";
import { WorkspaceNav } from "@/src/presentation/workspace-nav";

export const metadata: Metadata = { title: "Colecciones | knowIA" };

export default function ColeccionesPage() {
  return (
    <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6">
      <WorkspaceNav />
      <header className="mb-6">
        <h1 className="text-2xl font-semibold tracking-tight text-brand-950">
          Colecciones
        </h1>
        <p className="mt-2 max-w-2xl text-sm leading-6 text-ink-muted">
          Explora la base vectorial de knowIA: colecciones, fragmentos indexados y
          relaciones semánticas entre documentos.
        </p>
      </header>
      <Suspense fallback={<CargandoPanel mensaje="Consultando Qdrant…" />}>
        <ResumenColecciones />
      </Suspense>
    </main>
  );
}

async function ResumenColecciones() {
  let autenticado: boolean;
  try {
    autenticado = await haySesion();
  } catch (error) {
    return (
      <TarjetaError
        mensaje="No se pudo verificar la sesión."
        detalle={mensajeError(error)}
        volverHref="/"
      />
    );
  }
  if (!autenticado) redirect("/login");

  let colecciones;
  try {
    colecciones = await listarColecciones();
  } catch (error) {
    return (
      <TarjetaError
        mensaje="No se pudo consultar Qdrant."
        detalle={mensajeError(error)}
        volverHref="/"
      />
    );
  }

  if (colecciones.length === 0) {
    return (
      <EstadoVacio
        titulo="Todavía no hay colecciones"
        descripcion="Cuando el pipeline de ingesta indexe documentos aparecerán aquí, con sus fragmentos y dimensiones."
      />
    );
  }

  const totalPuntos = colecciones.reduce(
    (total, coleccion) => total + coleccion.puntos,
    0,
  );
  const dimensiones = [
    ...new Set(colecciones.flatMap((coleccion) => coleccion.dimensiones)),
  ].sort((a, b) => a - b);

  return (
    <>
      <div className="grid gap-4 sm:grid-cols-3">
        <TarjetaResumen
          etiqueta="Colecciones"
          valor={formatearNumero(colecciones.length)}
          detalle="Índices vectoriales activos"
        />
        <TarjetaResumen
          etiqueta="Puntos totales"
          valor={formatearNumero(totalPuntos)}
          detalle="Fragmentos con vector y payload"
        />
        <TarjetaResumen
          etiqueta="Dimensión"
          valor={dimensiones.length ? dimensiones.join(" / ") : "—"}
          detalle={
            dimensiones.length === 1
              ? "Dimensión de los embeddings"
              : "Dimensiones detectadas"
          }
        />
      </div>

      <section className="mt-6 overflow-hidden rounded-card border border-line bg-surface shadow-card">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[42rem] text-left text-sm">
            <thead className="border-b border-line bg-surface-muted text-xs uppercase tracking-wide text-ink-subtle">
              <tr>
                <th scope="col" className="px-5 py-3 font-medium">
                  Colección
                </th>
                <th scope="col" className="px-5 py-3 text-right font-medium">
                  Puntos
                </th>
                <th scope="col" className="px-5 py-3 text-right font-medium">
                  Vectores indexados
                </th>
                <th scope="col" className="px-5 py-3 text-right font-medium">
                  Dimensión
                </th>
                <th scope="col" className="px-5 py-3 font-medium">
                  Estado
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {colecciones.map((coleccion) => (
                <tr
                  key={coleccion.nombre}
                  className="transition-colors hover:bg-brand-50/40"
                >
                  <td className="px-5 py-4">
                    <Link
                      href={`/collections/${encodeURIComponent(coleccion.nombre)}`}
                      className="font-medium text-brand-800 hover:text-brand-950 hover:underline"
                    >
                      {coleccion.nombre}
                    </Link>
                    {coleccion.vectoresConNombre.length > 0 && (
                      <p className="mt-1 text-xs text-ink-subtle">
                        Vectores: {coleccion.vectoresConNombre.join(", ")}
                      </p>
                    )}
                  </td>
                  <td className="px-5 py-4 text-right tabular-nums text-ink">
                    {formatearNumero(coleccion.puntos)}
                  </td>
                  <td className="px-5 py-4 text-right tabular-nums text-ink-muted">
                    {formatearNumero(coleccion.vectoresIndexados)}
                  </td>
                  <td className="px-5 py-4 text-right tabular-nums text-ink-muted">
                    {coleccion.dimensiones.length
                      ? coleccion.dimensiones.join(" / ")
                      : "—"}
                  </td>
                  <td className="px-5 py-4">
                    <InsigniaEstado estado={coleccion.estado} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}

function TarjetaResumen({
  etiqueta,
  valor,
  detalle,
}: {
  etiqueta: string;
  valor: string;
  detalle: string;
}) {
  return (
    <div className="rounded-card border border-line bg-surface p-5 shadow-card">
      <p className="text-xs font-medium uppercase tracking-widest text-ink-subtle">
        {etiqueta}
      </p>
      <p className="mt-3 text-2xl font-semibold tabular-nums tracking-tight text-brand-950">
        {valor}
      </p>
      <p className="mt-1 text-xs text-ink-subtle">{detalle}</p>
    </div>
  );
}
