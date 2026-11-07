"use client";

import { useState, type FormEvent } from "react";
import { registrarColaborador } from "@/src/composition";
import { WorkspaceNav } from "../workspace-nav";

export function RegistroForm() {
  const [nombre, setNombre] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (loading) return;
    setError("");
    setSuccess("");
    if (password !== confirmation) {
      setError("Las contraseñas no coinciden.");
      return;
    }
    setLoading(true);
    try {
      const colaborador = await registrarColaborador({ nombre, email, password });
      setSuccess(`Colaborador ${colaborador.nombre} registrado con ID ${colaborador.id}.`);
      setNombre("");
      setEmail("");
      setPassword("");
      setConfirmation("");
    } catch (error) {
      setError(error instanceof Error ? error.message : "No se pudo registrar el colaborador.");
    } finally {
      setLoading(false);
    }
  }

  const inputClass = "rounded-lg border border-foreground/20 bg-transparent px-3 py-2 outline-none focus:border-teal-600";

  return (
    <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-8">
      <WorkspaceNav />
      <div className="mx-auto max-w-lg">
        <h1 className="text-2xl font-semibold">Registro de colaboradores</h1>
        <p className="mb-6 mt-2 text-sm leading-6 text-foreground/60">
          Registra un colaborador en knowIA. El identificador se asigna automáticamente.
        </p>
        <form onSubmit={submit} className="space-y-4 rounded-2xl border border-foreground/10 p-6">
          <fieldset disabled={loading} className="flex flex-col gap-4 disabled:opacity-60">
            <label className="flex flex-col gap-1 text-sm">
              Nombre completo
              <input required autoComplete="name" maxLength={120} value={nombre} onChange={(event) => setNombre(event.target.value)} className={inputClass} />
            </label>
            <label className="flex flex-col gap-1 text-sm">
              Correo electrónico
              <input required type="email" autoComplete="email" maxLength={254} value={email} onChange={(event) => setEmail(event.target.value)} className={inputClass} />
            </label>
            <label className="flex flex-col gap-1 text-sm">
              Contraseña
              <input required type="password" autoComplete="new-password" minLength={8} maxLength={128} value={password} onChange={(event) => setPassword(event.target.value)} className={inputClass} aria-describedby="password-help" />
              <span id="password-help" className="text-xs text-foreground/55">Entre 8 y 128 caracteres.</span>
            </label>
            <label className="flex flex-col gap-1 text-sm">
              Confirmar contraseña
              <input required type="password" autoComplete="new-password" minLength={8} maxLength={128} value={confirmation} onChange={(event) => setConfirmation(event.target.value)} className={inputClass} />
            </label>
            <button type="submit" className="rounded-lg bg-teal-700 px-4 py-3 font-medium text-white hover:bg-teal-800">
              {loading ? "Registrando..." : "Registrar colaborador"}
            </button>
          </fieldset>
          {error && <p role="alert" className="text-sm text-red-600 dark:text-red-400">{error}</p>}
          {success && <p role="status" className="text-sm text-teal-700 dark:text-teal-300">{success}</p>}
        </form>
      </div>
    </main>
  );
}
