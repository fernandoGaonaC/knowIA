"use client";

import { useRef, useState, type FormEvent } from "react";
import { subirDocumento } from "@/src/composition";
import { WorkspaceNav } from "../workspace-nav";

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
    <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-8">
      <WorkspaceNav />
      <h1 className="text-2xl font-semibold">Documentos</h1>
      <p className="mb-6 mt-2 text-sm text-foreground/60">
        Sube archivos PDF, DOCX, TXT o MD para tu base de conocimiento.
      </p>
      <form onSubmit={submit} className="rounded-2xl border border-foreground/10 p-6">
        <fieldset disabled={uploading} className="flex flex-col gap-4 disabled:opacity-60">
          <label className="flex flex-col gap-2 text-sm">
            Archivo
            <input ref={inputRef} required type="file" accept=".pdf,.docx,.txt,.md" onChange={(event) => setSelected(event.target.files?.[0] ?? null)} className="w-full text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-foreground/10 file:px-3 file:py-2" />
          </label>
          <label className="flex flex-col gap-2 text-sm">
            Área del documento
            <input required value={areas} onChange={(event) => setAreas(event.target.value)} placeholder="Ej: Finanzas" className="rounded-lg border border-foreground/20 bg-transparent px-3 py-2 outline-none focus:border-teal-600" />
          </label>
          <button type="submit" className="self-end rounded-lg bg-teal-700 px-6 py-2 font-medium text-white hover:bg-teal-800">
            {uploading ? "Subiendo..." : "Subir documento"}
          </button>
        </fieldset>
        {error && <p role="alert" className="mt-4 text-sm text-red-600 dark:text-red-400">{error}</p>}
        {success && <p role="status" className="mt-4 text-sm text-teal-700 dark:text-teal-300">{success}</p>}
      </form>
      <p className="mt-4 text-xs leading-5 text-foreground/55">
        El backend actual solo permite subir documentos; todavía no ofrece listado, descarga ni eliminación.
      </p>
    </main>
  );
}
