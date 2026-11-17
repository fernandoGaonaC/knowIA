"use client";

import { useState, type FormEvent } from "react";
import { registrarColaborador } from "@/src/composition";
import { WorkspaceNav } from "../workspace-nav";

const inputClass =
  "rounded-lg border border-line-strong bg-surface px-3 py-2 text-ink outline-none transition-colors placeholder:text-ink-subtle/70 focus:border-brand-600 focus:ring-2 focus:ring-brand-600/15";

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

  return (
    <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-8 sm:px-6">
      <WorkspaceNav />
      <div className="mx-auto max-w-lg">
        <h1 className="text-2xl font-semibold tracking-tight text-brand-950">
          Registro de colaboradores
        </h1>
        <p className="mb-6 mt-2 text-sm leading-6 text-ink-muted">
          Registra un colaborador en knowIA. El identificador se asigna automáticamente.
        </p>
        <form
          onSubmit={submit}
          className="space-y-4 rounded-card border border-line bg-surface p-6 shadow-card"
        >
          <fieldset disabled={loading} className="flex flex-col gap-4 disabled:opacity-60">
            <label className="flex flex-col gap-1.5 text-sm font-medium text-ink">
              Nombre completo
              <input
                required
                autoComplete="name"
                maxLength={120}
                value={nombre}
                onChange={(event) => setNombre(event.target.value)}
                className={inputClass}
              />
            </label>
            <label className="flex flex-col gap-1.5 text-sm font-medium text-ink">
              Correo electrónico
              <input
                required
                type="email"
                autoComplete="email"
                maxLength={254}
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                className={inputClass}
              />
            </label>
            <label className="flex flex-col gap-1.5 text-sm font-medium text-ink">
              Contraseña
              <input
                required
                type="password"
                autoComplete="new-password"
                minLength={8}
                maxLength={128}
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                className={inputClass}
                aria-describedby="password-help"
              />
              <span id="password-help" className="text-xs font-normal text-ink-subtle">
                Entre 8 y 128 caracteres.
              </span>
            </label>
            <label className="flex flex-col gap-1.5 text-sm font-medium text-ink">
              Confirmar contraseña
              <input
                required
                type="password"
                autoComplete="new-password"
                minLength={8}
                maxLength={128}
                value={confirmation}
                onChange={(event) => setConfirmation(event.target.value)}
                className={inputClass}
              />
            </label>
            <button
              type="submit"
              className="mt-1 rounded-lg bg-brand-700 px-4 py-3 font-medium text-white transition-colors hover:bg-brand-800 disabled:cursor-not-allowed"
            >
              {loading ? "Registrando..." : "Registrar colaborador"}
            </button>
          </fieldset>
          {error && (
            <p role="alert" className="rounded-lg bg-danger-surface px-3 py-2 text-sm text-danger">
              {error}
            </p>
          )}
          {success && (
            <p
              role="status"
              className="rounded-lg bg-success-surface px-3 py-2 text-sm text-success"
            >
              {success}
            </p>
          )}
        </form>
      </div>
    </main>
  );
}
