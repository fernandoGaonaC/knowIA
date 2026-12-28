import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { Suspense } from "react";

import { gestionarDocumentos } from "@/src/composition-servidor";
import type { ConteoArchivo } from "@/src/domain/colecciones";
import {
  contarPorArchivo,
  listarPuntos,
  nombreColeccionValido,
  obtenerColeccion,
} from "@/src/infrastructure/qdrant";
import { haySesion } from "@/src/infrastructure/session";
import {
  CargandoPanel,
  EstadoVacio,
  InsigniaEstado,
  TarjetaError,
  mensajeError,
} from "@/src/presentation/colecciones/ui";
import { formatearNumero, nombreArchivo } from "@/src/presentation/colecciones/formato";
import { ListaDocumentos } from "@/src/presentation/documentos/lista-documentos";
import { WorkspaceNav } from "@/src/presentation/workspace-nav";

export const metadata: Metadata = { title: "Colección | knowIA" };

const LIMITE_PUNTOS = 20;
const LIMITE_ARCHIVOS_GRAFICO = 20;

type Parametros = { name: string };
type Busqueda = { archivo?: string | string[]; offset?: string | string[] };

export default function ColeccionPage({
  params,
  searchParams,
}: PageProps<"/collections/[name]">) {
  return (
    <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6">
      <WorkspaceNav />
      <Suspense fallback={<CargandoPanel mensaje="Cargando la colección…" />}>
        <DetalleColeccion params={params} searchParams={searchParams} />
      </Suspense>
    </main>
  );
}

async function DetalleColeccion({
  params,
  searchParams,
}: {
  params: Promise<Parametros>;
  searchParams: Promise<Busqueda>;
}) {
  const { name } = await params;
  const busqueda = await searchParams;
  const archivo = primerValor(busqueda.archivo);
  const offset = primerValor(busqueda.offset);

  let autenticado: boolean;
  try {
    autenticado = await haySesion();
  } catch (error) {
    return (
      <TarjetaError
        mensaje="No se pudo verificar la sesión."
        detalle={mensajeError(error)}
        volverHref="/collections"
      />
    );
  }
  if (!autenticado) redirect("/login");

  if (!nombreColeccionValido(name)) {
    return (
      <TarjetaError
        mensaje="El nombre de la colección no es válido."
        detalle="Vuelve al listado y selecciona una colección existente."
        volverHref="/collections"
      />
    );
  }

  let datos;
  try {
    const [resumen, archivos, pagina, documentos] = await Promise.all([
      obtenerColeccion(name),
      contarPorArchivo(name),
      listarPuntos(name, {
        archivo,
        offset,
        limite: LIMITE_PUNTOS,
      }),
      gestionarDocumentos.listar(name),
    ]);
    datos = { resumen, archivos, pagina, documentos };
  } catch (error) {
    return (
      <TarjetaError
        mensaje={`No se pudo cargar la colección "${name}".`}
        detalle={mensajeError(error)}
        volverHref="/collections"
      />
    );
  }

  const { resumen, archivos, pagina, documentos } = datos;
  const maximo = archivos.reduce(
    (mayor, archivoActual) => Math.max(mayor, archivoActual.cantidad),
    0,
  );
  const archivosVisibles = archivos.slice(0, LIMITE_ARCHIVOS_GRAFICO);
  const urlGrafo = `/collections/${encodeURIComponent(name)}/graph`;

  return (
    <>
      <div className="mb-6">
        <Link
          href="/collections"
          className="text-sm font-medium text-brand-700 hover:text-brand-900"
        >
          ← Colecciones
        </Link>
        <div className="mt-3 flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <h1 className="break-words text-2xl font-semibold tracking-tight text-brand-950">
              {resumen.nombre}
            </h1>
            <p className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-ink-muted">
              <InsigniaEstado estado={resumen.estado} />
              <span>{formatearNumero(resumen.puntos)} puntos</span>
              <span>{formatearNumero(resumen.vectoresIndexados)} vectores indexados</span>
              {resumen.dimensiones.length > 0 && (
                <span>Dimensión {resumen.dimensiones.join(" / ")}</span>
              )}
              {resumen.distancia && (
                <span className="text-ink-subtle">Distancia {resumen.distancia}</span>
              )}
            </p>
            {resumen.vectoresConNombre.length > 0 && (
              <p className="mt-1 text-xs text-ink-subtle">
                Vectores con nombre: {resumen.vectoresConNombre.join(", ")}
              </p>
            )}
            {resumen.errorOptimizador && (
              <p className="mt-2 rounded-lg bg-warning-surface px-3 py-2 text-xs leading-5 text-warning">
                Optimizador: {resumen.errorOptimizador}
              </p>
            )}
          </div>
          <Link
            href={urlGrafo}
            className="rounded-lg bg-brand-700 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brand-800"
          >
            Ver grafo semántico
          </Link>
        </div>
      </div>

      <section className="rounded-card border border-line bg-surface p-5 shadow-card">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="font-semibold text-brand-900">Documentos indexados</h2>
          <p className="text-xs text-ink-subtle">
            {formatearNumero(documentos.documentos.length)} documentos ·{" "}
            {formatearNumero(documentos.totalPuntos)} fragmentos
          </p>
        </div>
        <p className="mt-1 text-sm text-ink-muted">
          Cada documento reúne sus chunks; al eliminarlo se retiran todos sus
          fragmentos de esta colección en Qdrant.
        </p>
        <div className="mt-5">
          <ListaDocumentos
            documentos={documentos.documentos}
            coleccionFiltro={name}
            truncado={documentos.truncado}
          />
        </div>
      </section>

      <section className="mt-6 rounded-card border border-line bg-surface p-5 shadow-card">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="font-semibold text-brand-900">Fragmentos por archivo</h2>
          <p className="text-xs text-ink-subtle">
            {formatearNumero(archivos.length)} archivos · agrupado por el campo{" "}
            <code className="rounded bg-surface-muted px-1.5 py-0.5 font-mono text-[0.7rem]">
              fuente
            </code>
          </p>
        </div>

        {archivosVisibles.length === 0 ? (
          <p className="mt-4 text-sm text-ink-muted">
            No hay archivos identificados en el payload de esta colección.
          </p>
        ) : (
          <div className="mt-5 flex flex-col gap-2.5">
            {archivosVisibles.map((archivoActual) => (
              <BarraArchivo
                key={archivoActual.archivo}
                coleccion={name}
                archivo={archivoActual}
                maximo={maximo}
                activo={archivoActual.archivo === archivo}
              />
            ))}
            {archivos.length > archivosVisibles.length && (
              <p className="mt-1 text-xs text-ink-subtle">
                Mostrando los {LIMITE_ARCHIVOS_GRAFICO} archivos con más fragmentos de{" "}
                {formatearNumero(archivos.length)}.
              </p>
            )}
          </div>
        )}
      </section>

      <section className="mt-6 rounded-card border border-line bg-surface p-5 shadow-card">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2 className="font-semibold text-brand-900">Fragmentos</h2>
            <p className="mt-1 text-sm text-ink-muted">
              {archivo
                ? `Filtrados por "${nombreArchivo(archivo)}".`
                : "Primeros puntos de la colección, sin vectores."}
            </p>
          </div>
          <form
            method="get"
            action={`/collections/${encodeURIComponent(name)}`}
            className="flex flex-wrap items-end gap-2"
          >
            <label className="flex flex-col gap-1 text-xs font-medium text-ink-muted">
              Archivo
              <select
                name="archivo"
                defaultValue={archivo ?? ""}
                className="min-w-[16rem] rounded-lg border border-line-strong bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-600/15"
              >
                <option value="">Todos los archivos</option>
                {archivos.map((opcion) => (
                  <option key={opcion.archivo} value={opcion.archivo}>
                    {nombreArchivo(opcion.archivo)} ({formatearNumero(opcion.cantidad)})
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
            {archivo && (
              <Link
                href={`/collections/${encodeURIComponent(name)}`}
                className="px-2 py-2 text-sm font-medium text-ink-muted hover:text-brand-800"
              >
                Limpiar
              </Link>
            )}
          </form>
        </div>

        {pagina.puntos.length === 0 ? (
          <div className="mt-5">
            <EstadoVacio
              titulo="No hay fragmentos que mostrar"
              descripcion={
                archivo
                  ? "Ningún punto coincide con el archivo seleccionado. Prueba con otro filtro."
                  : "Esta colección todavía no contiene puntos indexados."
              }
              accion={
                archivo ? (
                  <Link
                    href={`/collections/${encodeURIComponent(name)}`}
                    className="text-sm font-medium text-brand-700 hover:text-brand-900"
                  >
                    Quitar filtro
                  </Link>
                ) : undefined
              }
            />
          </div>
        ) : (
          <ul className="mt-5 flex flex-col gap-3">
            {pagina.puntos.map((punto) => (
              <li
                key={punto.id}
                className="rounded-xl border border-line bg-surface-muted/60 p-4"
              >
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-ink-subtle">
                  <span className="font-mono text-ink">#{punto.id}</span>
                  {textoDePayload(punto.payload, "fuente") && (
                    <span
                      className="max-w-full truncate"
                      title={textoDePayload(punto.payload, "fuente") ?? undefined}
                    >
                      {nombreArchivo(textoDePayload(punto.payload, "fuente") ?? "")}
                    </span>
                  )}
                  {numeroDePayload(punto.payload, "chunk_index") !== null && (
                    <span>
                      fragmento {numeroDePayload(punto.payload, "chunk_index")}
                    </span>
                  )}
                </div>
                <pre className="mt-3 max-h-64 overflow-auto rounded-lg border border-line bg-surface p-3 text-xs leading-5 text-ink">
                  {JSON.stringify(punto.payload, null, 2)}
                </pre>
              </li>
            ))}
          </ul>
        )}

        <nav
          aria-label="Paginación de fragmentos"
          className="mt-5 flex items-center justify-between gap-3 border-t border-line pt-4 text-sm"
        >
          {offset ? (
            <Link
              href={urlDetalle(name, { archivo })}
              className="font-medium text-brand-700 hover:text-brand-900"
            >
              ← Primera página
            </Link>
          ) : (
            <span className="text-ink-subtle">Primera página</span>
          )}
          {pagina.siguienteOffset ? (
            <Link
              href={urlDetalle(name, {
                archivo,
                offset: pagina.siguienteOffset,
              })}
              className="rounded-lg border border-line-strong px-3 py-1.5 font-medium text-brand-800 transition-colors hover:bg-brand-50"
            >
              Siguiente →
            </Link>
          ) : (
            <span className="text-ink-subtle">Fin de la lista</span>
          )}
        </nav>
      </section>
    </>
  );
}

function BarraArchivo({
  coleccion,
  archivo,
  maximo,
  activo,
}: {
  coleccion: string;
  archivo: ConteoArchivo;
  maximo: number;
  activo: boolean;
}) {
  const porcentaje = maximo > 0 ? Math.max(2, (archivo.cantidad / maximo) * 100) : 0;
  return (
    <Link
      href={urlDetalle(coleccion, { archivo: archivo.archivo })}
      title={archivo.archivo}
      className={`group grid grid-cols-[minmax(0,15rem)_1fr_auto] items-center gap-3 rounded-lg px-2 py-1.5 transition-colors hover:bg-brand-50/70 ${
        activo ? "bg-brand-50 ring-1 ring-brand-200" : ""
      }`}
    >
      <span className="truncate text-xs text-ink-muted group-hover:text-brand-800">
        {nombreArchivo(archivo.archivo)}
      </span>
      <span className="h-2.5 overflow-hidden rounded-full bg-surface-muted">
        <span
          className={`block h-full rounded-full ${
            activo ? "bg-brand-700" : "bg-brand-400"
          }`}
          style={{ width: `${porcentaje}%` }}
        />
      </span>
      <span className="w-14 text-right text-xs tabular-nums text-ink-subtle">
        {formatearNumero(archivo.cantidad)}
      </span>
    </Link>
  );
}

function urlDetalle(
  nombre: string,
  opciones: { archivo?: string; offset?: string },
): string {
  const parametros = new URLSearchParams();
  if (opciones.archivo) parametros.set("archivo", opciones.archivo);
  if (opciones.offset) parametros.set("offset", opciones.offset);
  const consulta = parametros.toString();
  return `/collections/${encodeURIComponent(nombre)}${consulta ? `?${consulta}` : ""}`;
}

function primerValor(valor: string | string[] | undefined): string | undefined {
  if (Array.isArray(valor)) return valor[0];
  return valor;
}

function textoDePayload(
  payload: Record<string, unknown>,
  campo: string,
): string | null {
  const valor = payload[campo];
  return typeof valor === "string" && valor.trim() ? valor : null;
}

function numeroDePayload(
  payload: Record<string, unknown>,
  campo: string,
): number | null {
  const valor = payload[campo];
  return typeof valor === "number" && Number.isFinite(valor) ? valor : null;
}
