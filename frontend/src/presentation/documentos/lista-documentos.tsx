"use client";

import { useRouter } from "next/navigation";
import { useMemo, useState, useTransition } from "react";

import { eliminarDocumentoAccion } from "@/app/documentos/actions";
import type {
  DocumentoIndexado,
  ReferenciaDocumento,
} from "@/src/domain/documentos-indexados";
import { EstadoVacio } from "@/src/presentation/colecciones/ui";
import { formatearNumero, nombreArchivo } from "@/src/presentation/colecciones/formato";

type Props = {
  documentos: DocumentoIndexado[];
  /** Si se indica, todos los documentos pertenecen a esa colección. */
  coleccionFiltro?: string;
  truncado?: boolean;
};

type Aviso = { tipo: "ok" | "error"; texto: string };

export function ListaDocumentos({
  documentos,
  coleccionFiltro,
  truncado = false,
}: Props) {
  const router = useRouter();
  const [busqueda, setBusqueda] = useState("");
  const [confirmando, setConfirmando] = useState<string | null>(null);
  const [aviso, setAviso] = useState<Aviso | null>(null);
  const [pendiente, iniciarTransicion] = useTransition();

  const visibles = useMemo(() => {
    const termino = busqueda.trim().toLocaleLowerCase("es");
    if (!termino) return documentos;
    return documentos.filter((documento) =>
      [
        documento.nombre,
        documento.documentoId,
        documento.area,
        documento.valor,
        documento.coleccion,
      ]
        .filter((valor): valor is string => Boolean(valor))
        .some((valor) => valor.toLocaleLowerCase("es").includes(termino)),
    );
  }, [busqueda, documentos]);

  function referenciaDe(documento: DocumentoIndexado): ReferenciaDocumento {
    return {
      coleccion: documento.coleccion,
      criterio: documento.criterio,
      valor: documento.valor,
      ...(documento.criterio === "punto" ? { ids: documento.ids } : {}),
    };
  }

  function eliminar(documento: DocumentoIndexado) {
    setAviso(null);
    iniciarTransicion(async () => {
      try {
        const resultado = await eliminarDocumentoAccion(referenciaDe(documento));
        if (!resultado.ok) {
          setAviso({ tipo: "error", texto: resultado.error });
          return;
        }
        setConfirmando(null);
        setAviso({
          tipo: "ok",
          texto: `Se eliminaron ${formatearNumero(resultado.eliminados)} ${
            resultado.eliminados === 1 ? "fragmento" : "fragmentos"
          } de "${documento.nombre}".`,
        });
        router.refresh();
      } catch {
        setAviso({
          tipo: "error",
          texto: "No se pudo completar la eliminación. Inténtalo de nuevo.",
        });
      }
    });
  }

  return (
    <div>
      {aviso && (
        <p
          role={aviso.tipo === "error" ? "alert" : "status"}
          className={`mb-4 rounded-lg px-3 py-2 text-sm ${
            aviso.tipo === "error"
              ? "bg-danger-surface text-danger"
              : "bg-success-surface text-success"
          }`}
        >
          {aviso.texto}
        </p>
      )}

      {truncado && (
        <p className="mb-4 rounded-lg bg-warning-surface px-3 py-2 text-xs leading-5 text-warning">
          La colección supera el límite de puntos escaneados; la lista puede estar
          incompleta.
        </p>
      )}

      {documentos.length > 0 && (
        <label className="mb-4 flex max-w-md flex-col gap-1 text-xs font-medium text-ink-muted">
          Buscar documento
          <input
            type="search"
            value={busqueda}
            onChange={(event) => setBusqueda(event.target.value)}
            placeholder="Nombre, ID o área…"
            className="rounded-lg border border-line-strong bg-surface px-3 py-2 text-sm text-ink outline-none placeholder:text-ink-subtle/70 focus:border-brand-600 focus:ring-2 focus:ring-brand-600/15"
          />
        </label>
      )}

      {documentos.length === 0 ? (
        <EstadoVacio
          titulo="No hay documentos indexados"
          descripcion="Cuando se indexen documentos en Qdrant aparecerán aquí, agrupados por documento con todos sus fragmentos."
        />
      ) : visibles.length === 0 ? (
        <EstadoVacio
          titulo="Sin resultados"
          descripcion="Ningún documento coincide con la búsqueda."
          accion={
            <button
              type="button"
              onClick={() => setBusqueda("")}
              className="text-sm font-medium text-brand-700 hover:text-brand-900"
            >
              Limpiar búsqueda
            </button>
          }
        />
      ) : (
        <div className="overflow-x-auto rounded-xl border border-line">
          <table className="w-full min-w-[44rem] text-left text-sm">
            <thead className="border-b border-line bg-surface-muted text-xs uppercase tracking-wide text-ink-subtle">
              <tr>
                <th scope="col" className="px-4 py-3 font-medium">
                  Documento
                </th>
                {!coleccionFiltro && (
                  <th scope="col" className="px-4 py-3 font-medium">
                    Colección
                  </th>
                )}
                <th scope="col" className="px-4 py-3 text-right font-medium">
                  Fragmentos
                </th>
                <th scope="col" className="px-4 py-3 text-right font-medium">
                  Acción
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {visibles.map((documento) => {
                const enConfirmacion = confirmando === documento.clave;
                return (
                  <tr
                    key={documento.clave}
                    className="transition-colors hover:bg-brand-50/40"
                  >
                    <td className="max-w-[24rem] px-4 py-3">
                      <p
                        className="truncate font-medium text-brand-900"
                        title={documento.nombre}
                      >
                        {nombreArchivo(documento.nombre)}
                      </p>
                      <p className="mt-0.5 truncate text-xs text-ink-subtle" title={documento.valor}>
                        {documento.documentoId
                          ? `ID: ${documento.documentoId}`
                          : `Origen: ${documento.valor}`}
                        {documento.area ? ` · Área: ${documento.area}` : ""}
                      </p>
                      {documento.vistaPrevia && (
                        <p className="mt-1 truncate text-xs text-ink-subtle/80" title={documento.vistaPrevia}>
                          {documento.vistaPrevia}
                        </p>
                      )}
                    </td>
                    {!coleccionFiltro && (
                      <td className="px-4 py-3 text-xs text-ink-muted">
                        <code className="rounded bg-surface-muted px-1.5 py-0.5 font-mono">
                          {documento.coleccion}
                        </code>
                      </td>
                    )}
                    <td className="px-4 py-3 text-right align-top">
                      <span
                        className={`inline-flex rounded-full px-2.5 py-1 text-xs font-medium ${
                          documento.chunks === 1
                            ? "bg-surface-muted text-ink-muted"
                            : "bg-brand-50 text-brand-800"
                        }`}
                      >
                        {formatearNumero(documento.chunks)}{" "}
                        {documento.chunks === 1 ? "fragmento" : "fragmentos"}
                      </span>
                      {documento.primerChunk !== null &&
                        documento.ultimoChunk !== null && (
                          <p className="mt-1 text-xs tabular-nums text-ink-subtle">
                            índices {documento.primerChunk}–{documento.ultimoChunk}
                          </p>
                        )}
                    </td>
                    <td className="px-4 py-3 text-right align-top">
                      {enConfirmacion ? (
                        <div className="inline-flex flex-col items-end gap-2">
                          <p className="text-xs font-medium text-danger">
                            ¿Eliminar {formatearNumero(documento.chunks)}{" "}
                            {documento.chunks === 1 ? "fragmento" : "fragmentos"}?
                          </p>
                          <div className="flex items-center gap-2">
                            <button
                              type="button"
                              disabled={pendiente}
                              onClick={() => setConfirmando(null)}
                              className="rounded-lg border border-line-strong px-2.5 py-1.5 text-xs font-medium text-ink-muted transition-colors hover:bg-surface-muted disabled:opacity-50"
                            >
                              Cancelar
                            </button>
                            <button
                              type="button"
                              disabled={pendiente}
                              onClick={() => eliminar(documento)}
                              className="rounded-lg bg-danger px-2.5 py-1.5 text-xs font-medium text-white transition-colors hover:brightness-95 disabled:cursor-not-allowed disabled:opacity-60"
                            >
                              {pendiente ? "Eliminando…" : "Sí, eliminar"}
                            </button>
                          </div>
                        </div>
                      ) : (
                        <button
                          type="button"
                          disabled={pendiente}
                          onClick={() => {
                            setAviso(null);
                            setConfirmando(documento.clave);
                          }}
                          className="rounded-lg border border-danger/30 px-2.5 py-1.5 text-xs font-medium text-danger transition-colors hover:bg-danger-surface disabled:cursor-not-allowed disabled:opacity-60"
                        >
                          Eliminar
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
