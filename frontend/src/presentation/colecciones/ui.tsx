import type { ReactNode } from "react";

import type { EstadoColeccion } from "@/src/domain/colecciones";

export function mensajeError(
  error: unknown,
  respaldo = "No se pudieron cargar los datos.",
): string {
  return error instanceof Error && error.message ? error.message : respaldo;
}

const ESTILOS_ESTADO: Record<EstadoColeccion, string> = {
  green: "bg-success-surface text-success",
  yellow: "bg-warning-surface text-warning",
  red: "bg-danger-surface text-danger",
  grey: "bg-surface-muted text-ink-muted",
};

const ETIQUETAS_ESTADO: Record<EstadoColeccion, string> = {
  green: "Operativa",
  yellow: "Optimizando",
  red: "Con errores",
  grey: "Sin datos",
};

export function InsigniaEstado({ estado }: { estado: EstadoColeccion }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ${ESTILOS_ESTADO[estado]}`}
    >
      <span aria-hidden="true" className="size-1.5 rounded-full bg-current" />
      {ETIQUETAS_ESTADO[estado]}
    </span>
  );
}

export function TarjetaError({
  mensaje,
  detalle,
  volverHref = "/collections",
}: {
  mensaje: string;
  detalle?: string;
  volverHref?: string;
}) {
  return (
    <div className="rounded-card border border-danger/30 bg-surface p-6 shadow-card">
      <p role="alert" className="text-sm font-medium text-danger">
        {mensaje}
      </p>
      {detalle && <p className="mt-2 text-sm leading-6 text-ink-muted">{detalle}</p>}
      <a
        href={volverHref}
        className="mt-4 inline-flex text-sm font-medium text-brand-700 hover:text-brand-900"
      >
        ← Volver
      </a>
    </div>
  );
}

export function CargandoPanel({
  mensaje = "Cargando…",
}: {
  mensaje?: string;
}) {
  return (
    <div
      role="status"
      className="flex items-center gap-3 rounded-card border border-line bg-surface p-6 text-sm text-ink-muted shadow-card"
    >
      <span
        aria-hidden="true"
        className="size-4 animate-spin rounded-full border-2 border-brand-200 border-t-brand-700"
      />
      {mensaje}
    </div>
  );
}

export function EstadoVacio({
  titulo,
  descripcion,
  accion,
}: {
  titulo: string;
  descripcion: string;
  accion?: ReactNode;
}) {
  return (
    <div className="rounded-card border border-dashed border-line-strong bg-surface p-8 text-center shadow-card">
      <p className="font-medium text-brand-900">{titulo}</p>
      <p className="mx-auto mt-2 max-w-md text-sm leading-6 text-ink-muted">
        {descripcion}
      </p>
      {accion && <div className="mt-4">{accion}</div>}
    </div>
  );
}
