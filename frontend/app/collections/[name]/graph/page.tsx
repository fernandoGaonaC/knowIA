import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { Suspense } from "react";

import {
  GrafoSinPuntosError,
  PuntoNoEncontradoError,
  construirGrafo,
} from "@/src/infrastructure/grafo";
import { nombreColeccionValido } from "@/src/infrastructure/qdrant";
import { haySesion } from "@/src/infrastructure/session";
import { GrafoColeccion } from "@/src/presentation/colecciones/grafo-coleccion";
import {
  CargandoPanel,
  EstadoVacio,
  TarjetaError,
  mensajeError,
} from "@/src/presentation/colecciones/ui";
import { formatearNumero } from "@/src/presentation/colecciones/formato";
import { WorkspaceNav } from "@/src/presentation/workspace-nav";

export const metadata: Metadata = { title: "Grafo semántico | knowIA" };

const ID_VALIDO = /^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/;

export default function GrafoPage({
  params,
  searchParams,
}: PageProps<"/collections/[name]/graph">) {
  return (
    <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6">
      <WorkspaceNav />
      <Suspense fallback={<CargandoPanel mensaje="Preparando el grafo…" />}>
        <ContenidoGrafo params={params} searchParams={searchParams} />
      </Suspense>
    </main>
  );
}

async function ContenidoGrafo({
  params,
  searchParams,
}: {
  params: Promise<{ name: string }>;
  searchParams: Promise<{ id?: string | string[] }>;
}) {
  const { name } = await params;
  const busqueda = await searchParams;
  const idInicial = Array.isArray(busqueda.id) ? busqueda.id[0] : busqueda.id;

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
  if (idInicial && !ID_VALIDO.test(idInicial)) {
    return (
      <TarjetaError
        mensaje="El identificador del punto no es válido."
        detalle="Usa el ID de un fragmento (UUID o número) de esta colección."
        volverHref={`/collections/${encodeURIComponent(name)}`}
      />
    );
  }

  let datos;
  try {
    datos = await construirGrafo(name, idInicial ?? null);
  } catch (error) {
    if (error instanceof GrafoSinPuntosError) {
      return (
        <EstadoVacio
          titulo="La colección está vacía"
          descripcion="No hay fragmentos indexados que podamos representar como grafo."
          accion={
            <Link
              href="/collections"
              className="text-sm font-medium text-brand-700 hover:text-brand-900"
            >
              Volver a las colecciones
            </Link>
          }
        />
      );
    }
    if (error instanceof PuntoNoEncontradoError) {
      return (
        <TarjetaError
          mensaje={error.message}
          detalle="Comprueba el ID o abre el grafo sin especificar punto para empezar por el primero."
          volverHref={`/collections/${encodeURIComponent(name)}/graph`}
        />
      );
    }
    return (
      <TarjetaError
        mensaje={`No se pudo cargar el grafo de "${name}".`}
        detalle={mensajeError(error)}
        volverHref={`/collections/${encodeURIComponent(name)}`}
      />
    );
  }

  const { resumen, grafo, usando } = datos;

  return (
    <>
      <div className="mb-5">
        <Link
          href={`/collections/${encodeURIComponent(name)}`}
          className="text-sm font-medium text-brand-700 hover:text-brand-900"
        >
          ← {name}
        </Link>
        <h1 className="mt-3 text-2xl font-semibold tracking-tight text-brand-950">
          Grafo semántico
        </h1>
        <p className="mt-2 text-sm leading-6 text-ink-muted">
          Cada nodo es un fragmento de la colección. Las aristas unen cada fragmento
          con sus vecinos más cercanos en el espacio vectorial.
          {usando && (
            <span className="text-ink-subtle"> Vector usado: {usando}.</span>
          )}
        </p>
        <p className="mt-1 text-xs text-ink-subtle">
          {formatearNumero(resumen.puntos)} puntos disponibles · Haz clic en un nodo
          para ver su información; vuelve a hacer clic para expandir sus vecinos.
        </p>
      </div>

      <GrafoColeccion
        key={name}
        coleccion={name}
        grafoInicial={grafo}
        usando={usando}
      />
    </>
  );
}
