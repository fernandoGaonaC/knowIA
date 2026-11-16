"use client";

import { useEffect, useState } from "react";
import type { Mermaid } from "mermaid";

let mermaidPromise: Promise<Mermaid> | undefined;

function loadMermaid() {
  mermaidPromise ??= import("mermaid").then(({ default: mermaid }) => {
    mermaid.initialize({
      startOnLoad: false,
      securityLevel: "strict",
      suppressErrorRendering: true,
      theme: "neutral",
      flowchart: { htmlLabels: false },
    });
    return mermaid;
  });
  return mermaidPromise;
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
      let container: HTMLDivElement | undefined;
      try {
        const mermaid = await loadMermaid();
        if (!active) return;
        container = document.createElement("div");
        container.style.cssText = "position:absolute;left:-10000px;top:0;visibility:hidden";
        container.setAttribute("aria-hidden", "true");
        document.body.append(container);
        const { svg } = await mermaid.render(
          `mermaid-${crypto.randomUUID()}`,
          code,
          container,
        );
        if (active) setResult({ code, svg });
      } catch {
        if (active) setResult({ code, error: true });
      } finally {
        container?.remove();
      }
    }

    void render();
    return () => { active = false; };
  }, [code]);

  return (
    <figure className="my-3 min-w-0">
      <figcaption className="mb-2 text-xs font-medium text-foreground/60">
        Diagrama
      </figcaption>
      {current?.svg ? (
        <div
          role="img"
          aria-label="Diagrama de la respuesta"
          className="overflow-x-auto rounded-xl border border-foreground/10 bg-white p-3 text-slate-900 [&_svg]:mx-auto [&_svg]:h-auto [&_svg]:max-w-full"
          dangerouslySetInnerHTML={{ __html: current.svg }}
        />
      ) : current?.error ? (
        <div className="rounded-xl border border-foreground/10 p-3">
          <p role="status" className="text-sm text-foreground/65">
            No se pudo renderizar el diagrama. Puedes consultar el código Mermaid.
          </p>
          <pre className="mt-2 overflow-x-auto whitespace-pre text-xs leading-5">
            <code>{code}</code>
          </pre>
        </div>
      ) : (
        <p role="status" className="text-sm text-foreground/60">
          Renderizando diagrama...
        </p>
      )}
    </figure>
  );
}
