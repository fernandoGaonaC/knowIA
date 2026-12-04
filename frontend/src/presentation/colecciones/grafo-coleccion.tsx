"use client";

import dynamic from "next/dynamic";
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import type {
  EnlaceGrafo,
  NodoGrafo,
  RespuestaGrafo,
} from "@/src/domain/colecciones";
import {
  formatearNumero,
  nombreArchivo,
  resumirTexto,
} from "./formato";

const ForceGraph2D = dynamic(() => import("react-force-graph-2d"), {
  ssr: false,
  loading: () => (
    <div className="flex h-[540px] items-center justify-center text-sm text-ink-muted">
      Preparando el lienzo…
    </div>
  ),
});

const PALETA = [
  "#257de0",
  "#f47230",
  "#00b894",
  "#f2a600",
  "#ee7fac",
  "#6a4ce2",
] as const;
const COLOR_OTROS = "#94a3b8";

const AVISO_SELECCION =
  "Selecciona un nodo para ver su archivo, fragmento y texto. Vuelve a pulsarlo para expandir sus vecinos.";

type NodoVisual = NodoGrafo & { x?: number; y?: number };

export function GrafoColeccion({
  coleccion,
  grafoInicial,
  usando,
}: {
  coleccion: string;
  grafoInicial: RespuestaGrafo;
  usando?: string;
}) {
  const centroInicial = grafoInicial.centro;
  const [nodos, setNodos] = useState<NodoGrafo[]>(grafoInicial.nodos);
  const [enlaces, setEnlaces] = useState<EnlaceGrafo[]>(grafoInicial.enlaces);
  const [archivosOrden, setArchivosOrden] = useState<string[]>(() =>
    ordenarArchivos(grafoInicial.nodos),
  );
  const [centro, setCentro] = useState<string | null>(centroInicial);
  const [seleccionado, setSeleccionado] = useState<string | null>(null);
  const [idEntrada, setIdEntrada] = useState(centroInicial);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState("");
  const [ancho, setAncho] = useState(900);
  const contenedorRef = useRef<HTMLDivElement>(null);

  const construirUrl = useCallback(
    (id?: string) => {
      const parametros = new URLSearchParams({ collection: coleccion });
      if (id) parametros.set("id", id);
      if (usando) parametros.set("usando", usando);
      return `/api/graph?${parametros.toString()}`;
    },
    [coleccion, usando],
  );

  const pedirGrafo = useCallback(
    async (id?: string): Promise<RespuestaGrafo> => {
      const respuesta = await fetch(construirUrl(id), { cache: "no-store" });
      const cuerpo: unknown = await respuesta.json().catch(() => null);

      if (!respuesta.ok) {
        const detalle =
          cuerpo &&
          typeof cuerpo === "object" &&
          "error" in cuerpo &&
          typeof cuerpo.error === "string"
            ? cuerpo.error
            : `El servidor respondió con error ${respuesta.status}.`;
        throw new Error(detalle);
      }

      if (
        !cuerpo ||
        typeof cuerpo !== "object" ||
        !("nodos" in cuerpo) ||
        !Array.isArray(cuerpo.nodos) ||
        !("enlaces" in cuerpo) ||
        !Array.isArray(cuerpo.enlaces) ||
        !("centro" in cuerpo) ||
        typeof cuerpo.centro !== "string"
      ) {
        throw new Error("El servidor devolvió un grafo con un formato inesperado.");
      }

      return cuerpo as RespuestaGrafo;
    },
    [construirUrl],
  );

  const cargar = useCallback(
    async (id?: string) => {
      setCargando(true);
      setError("");
      setSeleccionado(null);
      try {
        const datos = await pedirGrafo(id);
        setNodos(datos.nodos);
        setEnlaces(datos.enlaces);
        setArchivosOrden(ordenarArchivos(datos.nodos));
        setCentro(datos.centro);
        setIdEntrada(datos.centro);
      } catch (fallo) {
        setNodos([]);
        setEnlaces([]);
        setArchivosOrden([]);
        setCentro(null);
        setError(
          fallo instanceof Error
            ? fallo.message
            : "No se pudo cargar el grafo.",
        );
      } finally {
        setCargando(false);
      }
    },
    [pedirGrafo],
  );

  const expandir = useCallback(
    async (id: string) => {
      setCargando(true);
      setError("");
      try {
        const datos = await pedirGrafo(id);
        setNodos((previos) => {
          const porId = new Map(previos.map((nodo) => [nodo.id, nodo]));
          for (const nodo of datos.nodos) {
            if (!porId.has(nodo.id)) porId.set(nodo.id, nodo);
          }
          return [...porId.values()];
        });
        setEnlaces((previos) => {
          const claves = new Set(
            previos.map((enlace) => claveEnlace(enlace.source, enlace.target)),
          );
          const nuevos = datos.enlaces.filter(
            (enlace) => !claves.has(claveEnlace(enlace.source, enlace.target)),
          );
          return [...previos, ...nuevos];
        });
        setArchivosOrden((previos) => {
          const conocidos = new Set(previos);
          const agregados = ordenarArchivos(datos.nodos).filter(
            (archivo) => !conocidos.has(archivo),
          );
          return [...previos, ...agregados];
        });
        setSeleccionado(id);
      } catch (fallo) {
        setError(
          fallo instanceof Error
            ? fallo.message
            : "No se pudieron cargar los vecinos del nodo.",
        );
      } finally {
        setCargando(false);
      }
    },
    [pedirGrafo],
  );

  useEffect(() => {
    const elemento = contenedorRef.current;
    if (!elemento) return;
    const observador = new ResizeObserver((entradas) => {
      const medida = entradas[0]?.contentRect.width;
      if (medida && medida > 0) setAncho(Math.max(300, Math.floor(medida)));
    });
    observador.observe(elemento);
    return () => observador.disconnect();
  }, []);

  const datosGrafo = useMemo(
    () => ({
      nodes: nodos,
      links: enlaces.map((enlace) => ({ ...enlace })),
    }),
    [nodos, enlaces],
  );

  const indiceArchivo = useCallback(
    (archivo: string) => archivosOrden.indexOf(archivo),
    [archivosOrden],
  );

  const colorDe = useCallback(
    (archivo: string) => {
      const indice = indiceArchivo(archivo);
      if (indice < 0 || indice >= PALETA.length) return COLOR_OTROS;
      return PALETA[indice];
    },
    [indiceArchivo],
  );

  const dibujarNodo = useCallback(
    (nodo: NodoVisual, contexto: CanvasRenderingContext2D, escala: number) => {
      const x = nodo.x ?? 0;
      const y = nodo.y ?? 0;
      const id = String(nodo.id);
      const esCentro = id === centro;
      const esSeleccionado = id === seleccionado;
      const radio =
        (esCentro ? 8 : 4.5) +
        Math.min(4, Math.max(0, Number(nodo.score) || 0) * 2.5);

      contexto.beginPath();
      contexto.arc(x, y, radio, 0, Math.PI * 2);
      contexto.fillStyle = colorDe(nodo.archivo);
      contexto.fill();

      if (esCentro || esSeleccionado) {
        contexto.beginPath();
        contexto.arc(x, y, radio, 0, Math.PI * 2);
        contexto.lineWidth = (esSeleccionado ? 2.5 : 1.5) / escala;
        contexto.strokeStyle = "#0f1e33";
        contexto.stroke();
      }

      if (esCentro || esSeleccionado) {
        const etiqueta = nombreArchivo(nodo.archivo);
        contexto.font = `${11 / escala}px ui-sans-serif, system-ui, sans-serif`;
        contexto.textAlign = "center";
        contexto.textBaseline = "top";
        const anchoTexto = contexto.measureText(etiqueta).width;
        const altoTexto = 14 / escala;
        contexto.fillStyle = "rgba(255, 255, 255, 0.88)";
        contexto.fillRect(
          x - anchoTexto / 2 - 3,
          y + radio + 3,
          anchoTexto + 6,
          altoTexto,
        );
        contexto.fillStyle = "#0f1e33";
        contexto.fillText(etiqueta, x, y + radio + 4);
      }
    },
    [centro, colorDe, seleccionado],
  );

  const pintarArea = useCallback(
    (
      nodo: NodoVisual,
      color: string,
      contexto: CanvasRenderingContext2D,
    ) => {
      contexto.fillStyle = color;
      contexto.beginPath();
      contexto.arc(nodo.x ?? 0, nodo.y ?? 0, 9, 0, Math.PI * 2);
      contexto.fill();
    },
    [],
  );

  function alHacerClic(nodo: NodoVisual) {
    const id = String(nodo.id);
    if (id === seleccionado) {
      void expandir(id);
      return;
    }
    setSeleccionado(id);
  }

  const nodoSeleccionado =
    nodos.find((nodo) => nodo.id === seleccionado) ?? null;
  const archivosPrincipales = archivosOrden.slice(0, PALETA.length);
  const hayOtros = archivosOrden.length > PALETA.length;

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <form
          onSubmit={(evento) => {
            evento.preventDefault();
            void cargar(idEntrada.trim() || undefined);
          }}
          className="flex flex-wrap items-end gap-2"
        >
          <label className="flex flex-col gap-1 text-xs font-medium text-ink-muted">
            Punto de inicio
            <input
              value={idEntrada}
              onChange={(evento) => setIdEntrada(evento.target.value)}
              placeholder="UUID o número (vacío = primero)"
              spellCheck={false}
              className="w-72 max-w-full rounded-lg border border-line-strong bg-surface px-3 py-2 font-mono text-sm text-ink outline-none placeholder:font-sans placeholder:text-ink-subtle/70 focus:border-brand-600 focus:ring-2 focus:ring-brand-600/15"
            />
          </label>
          <button
            type="submit"
            disabled={cargando}
            className="rounded-lg border border-brand-200 bg-brand-50 px-3 py-2 text-sm font-medium text-brand-800 transition-colors hover:bg-brand-100 disabled:cursor-not-allowed disabled:opacity-60"
          >
            Ver vecindad
          </button>
        </form>

        <div className="flex items-center gap-3 text-xs text-ink-subtle">
          <span aria-live="polite">
            {formatearNumero(nodos.length)} nodos ·{" "}
            {formatearNumero(enlaces.length)} enlaces
          </span>
          <button
            type="button"
            onClick={() => {
              setSeleccionado(null);
              void cargar(centroInicial);
            }}
            disabled={cargando}
            className="rounded-lg border border-line-strong px-3 py-1.5 font-medium text-ink-muted transition-colors hover:bg-surface-muted disabled:cursor-not-allowed disabled:opacity-60"
          >
            Reiniciar
          </button>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-danger/30 bg-danger-surface px-4 py-3 text-sm text-danger"
        >
          <span>{error}</span>
          <button
            type="button"
            onClick={() => void cargar(idEntrada.trim() || undefined)}
            className="font-medium underline decoration-danger/40 underline-offset-2"
          >
            Reintentar
          </button>
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div
          ref={contenedorRef}
          className="relative overflow-hidden rounded-card border border-line bg-surface shadow-card"
        >
          {nodos.length > 0 ? (
            <ForceGraph2D
              key={centro ?? "inicial"}
              graphData={datosGrafo}
              width={ancho}
              height={540}
              backgroundColor="#ffffff"
              nodeLabel={(nodo) =>
                `${nombreArchivo((nodo as NodoVisual).archivo)} · fragmento ${
                  (nodo as NodoVisual).chunk ?? "?"
                }`
              }
              nodeCanvasObject={(nodo, contexto, escala) =>
                dibujarNodo(nodo as NodoVisual, contexto, escala)
              }
              nodePointerAreaPaint={(nodo, color, contexto) =>
                pintarArea(nodo as NodoVisual, color, contexto)
              }
              linkColor={() => "rgba(90, 110, 140, 0.35)"}
              linkWidth={(enlace) =>
                Math.max(
                  0.6,
                  Math.min(4.5, (Number(enlace.score) || 0) * 3.5),
                )
              }
              linkLabel={(enlace) =>
                `similitud ${(Number(enlace.score) || 0).toFixed(3)}`
              }
              onNodeClick={(nodo) => alHacerClic(nodo as NodoVisual)}
              cooldownTicks={140}
              d3VelocityDecay={0.3}
              warmupTicks={20}
            />
          ) : (
            <div className="flex h-[540px] items-center justify-center px-6 text-center text-sm text-ink-muted">
              {cargando
                ? "Calculando la vecindad del punto…"
                : "No hay nodos para dibujar."}
            </div>
          )}

          {cargando && nodos.length > 0 && (
            <div
              role="status"
              className="absolute inset-0 flex items-center justify-center bg-surface/60 text-sm font-medium text-ink-muted backdrop-blur-[1px]"
            >
              <span className="flex items-center gap-2 rounded-full bg-surface px-4 py-2 shadow-card">
                <span
                  aria-hidden="true"
                  className="size-3.5 animate-spin rounded-full border-2 border-brand-200 border-t-brand-700"
                />
                Calculando…
              </span>
            </div>
          )}
        </div>

        <aside className="flex flex-col gap-4">
          <section className="rounded-card border border-line bg-surface p-4 shadow-card">
            <h2 className="text-sm font-semibold text-brand-900">
              Nodo seleccionado
            </h2>
            {nodoSeleccionado ? (
              <div className="mt-3 flex flex-col gap-2 text-sm">
                <p className="font-mono text-xs break-all text-ink">
                  #{nodoSeleccionado.id}
                  {nodoSeleccionado.id === centro && (
                    <span className="ml-2 rounded-full bg-brand-50 px-2 py-0.5 font-sans text-[0.65rem] font-medium text-brand-700">
                      centro
                    </span>
                  )}
                </p>
                <p className="break-words text-ink-muted">
                  <span className="font-medium text-ink">Archivo:</span>{" "}
                  {nombreArchivo(nodoSeleccionado.archivo)}
                </p>
                <p className="text-ink-muted">
                  <span className="font-medium text-ink">Fragmento:</span>{" "}
                  {nodoSeleccionado.chunk ?? "—"}
                </p>
                <p className="text-ink-muted">
                  <span className="font-medium text-ink">Similitud:</span>{" "}
                  <span className="tabular-nums">
                    {nodoSeleccionado.score.toFixed(3)}
                  </span>
                </p>
                <div className="mt-1 max-h-64 overflow-auto rounded-lg border border-line bg-surface-muted p-3 text-xs leading-5 whitespace-pre-wrap text-ink">
                  {nodoSeleccionado.texto
                    ? resumirTexto(nodoSeleccionado.texto, 700)
                    : "El payload no incluye texto para este fragmento."}
                </div>
                <button
                  type="button"
                  onClick={() => void expandir(nodoSeleccionado.id)}
                  disabled={cargando}
                  className="mt-1 self-start rounded-lg border border-brand-200 bg-brand-50 px-3 py-1.5 text-xs font-medium text-brand-800 transition-colors hover:bg-brand-100 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  Expandir vecinos
                </button>
              </div>
            ) : (
              <p className="mt-2 text-xs leading-5 text-ink-subtle">
                {AVISO_SELECCION}
              </p>
            )}
          </section>

          <section className="rounded-card border border-line bg-surface p-4 shadow-card">
            <h2 className="text-sm font-semibold text-brand-900">
              Archivos
            </h2>
            {archivosPrincipales.length === 0 ? (
              <p className="mt-2 text-xs text-ink-subtle">
                Sin archivos en el payload.
              </p>
            ) : (
              <ul className="mt-3 flex flex-col gap-1.5 text-xs text-ink-muted">
                {archivosPrincipales.map((archivo) => (
                  <li
                    key={archivo}
                    className="flex items-center gap-2"
                    title={archivo}
                  >
                    <span
                      aria-hidden="true"
                      className="size-2.5 shrink-0 rounded-full"
                      style={{ backgroundColor: colorDe(archivo) }}
                    />
                    <span className="truncate">{nombreArchivo(archivo)}</span>
                  </li>
                ))}
                {hayOtros && (
                  <li className="flex items-center gap-2" title="Archivos adicionales">
                    <span
                      aria-hidden="true"
                      className="size-2.5 shrink-0 rounded-full"
                      style={{ backgroundColor: COLOR_OTROS }}
                    />
                    <span>Otros ({formatearNumero(archivosOrden.length - PALETA.length)})</span>
                  </li>
                )}
              </ul>
            )}
            <p className="mt-3 border-t border-line pt-3 text-[0.7rem] leading-5 text-ink-subtle">
              El color identifica el archivo de origen; los seis primeros archivos
              tienen color propio y el resto se agrupa como «Otros».
            </p>
          </section>
        </aside>
      </div>
    </div>
  );
}

function ordenarArchivos(nodos: NodoGrafo[]): string[] {
  return [...new Set(nodos.map((nodo) => nodo.archivo))].sort((a, b) =>
    a.localeCompare(b, "es"),
  );
}

function claveEnlace(
  origen: EnlaceGrafo["source"] | NodoVisual,
  destino: EnlaceGrafo["target"] | NodoVisual,
): string {
  const a = typeof origen === "object" ? String(origen.id) : String(origen);
  const b = typeof destino === "object" ? String(destino.id) : String(destino);
  return [a, b].sort().join("|");
}
