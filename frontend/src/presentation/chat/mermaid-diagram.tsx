"use client";

import { useEffect, useState } from "react";
import type { Mermaid } from "mermaid";
import { normalizeMermaidCode } from "./message-content";

let mermaidPromise: Promise<Mermaid> | undefined;
let renderQueue: Promise<unknown> = Promise.resolve();
let diagramCounter = 0;

function loadMermaid() {
  mermaidPromise ??= import("mermaid")
    .then(({ default: mermaid }) => {
      mermaid.initialize({
        startOnLoad: false,
        securityLevel: "strict",
        suppressErrorRendering: true,
        theme: "neutral",
        flowchart: { htmlLabels: false },
      });
      return mermaid;
    })
    .catch((error) => {
      mermaidPromise = undefined;
      throw error;
    });
  return mermaidPromise;
}

function enqueueRender<T>(task: () => Promise<T>): Promise<T> {
  const next = renderQueue.then(task, task);
  renderQueue = next.then(
    () => undefined,
    () => undefined,
  );
  return next;
}

type DiagramResult = {
  code: string;
  svg?: string;
  error?: boolean;
};

export function MermaidDiagram({ code }: { code: string }) {
  const [result, setResult] = useState<DiagramResult | null>(null);
  const current = result?.code === code ? result : null;

  useEffect(() => {
    let active = true;

    async function render() {
      const normalized = normalizeMermaidCode(code);
      if (!normalized) {
        if (active) setResult({ code, error: true });
        return;
      }

      try {
        const mermaid = await loadMermaid();
        if (!active) return;

        const svg = await enqueueRender(async () => {
          const candidates =
            normalized !== code.trim() ? [normalized, code] : [normalized];
          let lastError: unknown;

          for (const candidate of candidates) {
            const container = document.createElement("div");
            container.style.cssText =
              "position:absolute;left:-10000px;top:0;visibility:hidden";
            container.setAttribute("aria-hidden", "true");
            document.body.append(container);
            try {
              const id = `mermaid-diagram-${++diagramCounter}`;
              const rendered = await mermaid.render(id, candidate, container);
              return rendered.svg;
            } catch (err) {
              lastError = err;
            } finally {
              container.remove();
            }
          }
          throw lastError ?? new Error("Mermaid render failed");
        });

        if (active) setResult({ code, svg });
      } catch {
        if (active) setResult({ code, error: true });
      }
    }

    void render();
    return () => {
      active = false;
    };
  }, [code]);

  return (
    <figure className="my-3 min-w-0">
      <figcaption className="mb-2 text-xs font-medium text-ink-subtle">
        Diagrama
      </figcaption>
      {current?.svg ? (
        <div
          role="img"
          aria-label="Diagrama de la respuesta"
          className="overflow-x-auto rounded-xl border border-line bg-white p-3 text-ink [&_svg]:mx-auto [&_svg]:h-auto [&_svg]:max-w-full"
          dangerouslySetInnerHTML={{ __html: current.svg }}
        />
      ) : current?.error ? (
        <div className="rounded-xl border border-line bg-surface p-3">
          <p role="status" className="text-sm text-ink-muted">
            No se pudo renderizar el diagrama. Puedes consultar el código Mermaid.
          </p>
          <pre className="mt-2 overflow-x-auto whitespace-pre text-xs leading-5">
            <code>{code}</code>
          </pre>
        </div>
      ) : (
        <p role="status" className="text-sm text-ink-muted">
          Renderizando diagrama...
        </p>
      )}
    </figure>
  );
}
