"use client";

import { useRef, useState, type FormEvent } from "react";
import { subirDocumento } from "@/src/composition";
import { WorkspaceNav } from "../workspace-nav";

const inputClass =
  "rounded-lg border border-line-strong bg-surface px-3 py-2 text-ink outline-none transition-colors placeholder:text-ink-subtle/70 focus:border-brand-600 focus:ring-2 focus:ring-brand-600/15";

export function DocumentosForm() {
  const [selected, setSelected] = useState<File | null>(null);
  const [areas, setAreas] = useState("");
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (uploading) return;
    setError("");
    setSuccess("");
    if (!selected) {
      setError("Selecciona un archivo.");
      return;
    }
    setUploading(true);
    try {
      await subirDocumento({ archivo: selected, areas });
      setSuccess(`"${selected.name}" se procesó correctamente.`);
      setSelected(null);
      setAreas("");
      if (inputRef.current) inputRef.current.value = "";
    } catch (error) {
      setError(error instanceof Error ? error.message : "No se pudo subir el archivo.");
    } finally {
      setUploading(false);
    }
  }

  return (
    <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-8 sm:px-6">
      <WorkspaceNav />
      <h1 className="text-2xl font-semibold tracking-tight text-brand-950">Documentos</h1>
      <p className="mb-6 mt-2 text-sm text-ink-muted">
        Sube archivos PDF, DOCX, TXT o MD para tu base de conocimiento.
      </p>
      <form onSubmit={submit} className="rounded-card border border-line bg-surface p-6 shadow-card">
        <fieldset disabled={uploading} className="flex flex-col gap-5 disabled:opacity-60">
          <label className="flex flex-col gap-2 text-sm font-medium text-ink">
            Archivo
            <input
              ref={inputRef}
              required
              type="file"
              accept=".pdf,.docx,.txt,.md"
              onChange={(event) => setSelected(event.target.files?.[0] ?? null)}
              className="w-full rounded-lg border border-line bg-surface-muted px-3 py-2 text-sm text-ink-muted file:mr-3 file:rounded-md file:border-0 file:bg-brand-50 file:px-3 file:py-1.5 file:text-sm file:font-medium file:text-brand-700 hover:file:bg-brand-100"
            />
          </label>
          <label className="flex flex-col gap-2 text-sm font-medium text-ink">
            Área del documento
            <input
              required
              value={areas}
              onChange={(event) => setAreas(event.target.value)}
              placeholder="Ej: Finanzas"
              className={inputClass}
            />
          </label>
          <button
            type="submit"
            className="self-end rounded-lg bg-brand-700 px-6 py-2.5 font-medium text-white transition-colors hover:bg-brand-800 disabled:cursor-not-allowed"
          >
            {uploading ? "Subiendo..." : "Subir documento"}
          </button>
        </fieldset>
        {error && (
          <p role="alert" className="mt-4 rounded-lg bg-danger-surface px-3 py-2 text-sm text-danger">
            {error}
          </p>
        )}
        {success && (
          <p
            role="status"
            className="mt-4 rounded-lg bg-success-surface px-3 py-2 text-sm text-success"
          >
            {success}
          </p>
        )}
      </form>
      <p className="mt-4 text-xs leading-5 text-ink-subtle">
        El backend actual solo permite subir documentos; todavía no ofrece listado, descarga ni
        eliminación.
      </p>
    </main>
  );
}
