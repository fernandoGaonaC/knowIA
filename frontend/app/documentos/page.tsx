import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { Suspense } from "react";

import { haySesion } from "@/src/infrastructure/session";
import {
  CargandoPanel,
  TarjetaError,
  mensajeError,
} from "@/src/presentation/colecciones/ui";
import { DocumentosForm } from "@/src/presentation/documentos/documentos-form";
import { PanelDocumentos } from "@/src/presentation/documentos/panel-documentos";
import { WorkspaceNav } from "@/src/presentation/workspace-nav";

export const metadata: Metadata = { title: "Documentos | knowIA" };

type Busqueda = { coleccion?: string | string[] };

export default function DocumentosPage({
  searchParams,
}: PageProps<"/documentos">) {
  return (
    <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6">
      <WorkspaceNav />
      <Suspense fallback={<CargandoPanel mensaje="Cargando documentos…" />}>
        <ContenidoDocumentos searchParams={searchParams} />
      </Suspense>
    </main>
  );
}

async function ContenidoDocumentos({
  searchParams,
}: {
  searchParams: Promise<Busqueda>;
}) {
  const busqueda = await searchParams;
  const coleccion = Array.isArray(busqueda.coleccion)
    ? busqueda.coleccion[0]
    : busqueda.coleccion;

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

  return (
    <>
      <DocumentosForm />
      <Suspense fallback={<CargandoPanel mensaje="Consultando Qdrant…" />}>
        <PanelDocumentos coleccion={coleccion} />
      </Suspense>
    </>
  );
}
