"use client";

import { useEffect, useState } from "react";
import { API_URL, request } from "@/src/infrastructure/http";

type UsuarioGitHub = {
  login: string;
  nombre: string;
  avatar_url: string | null;
};

type SesionGitHub = {
  autenticado: boolean;
  usuario: UsuarioGitHub | null;
};

const ERRORES: Record<string, string> = {
  config: "La GitHub App no está configurada en el servidor.",
  state: "La sesión de autorización expiró. Inténtalo de nuevo.",
  codigo: "GitHub no devolvió un código de autorización.",
  token: "No se pudo obtener el token de GitHub.",
  conexion: "No se pudo conectar con GitHub. Inténtalo de nuevo.",
  denegado: "Cancelaste la autorización en GitHub.",
};

function esSesionGitHub(value: unknown): value is SesionGitHub {
  if (!value || typeof value !== "object" || !("autenticado" in value)) return false;
  return typeof value.autenticado === "boolean";
}

export default function LoginPage() {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [sesion, setSesion] = useState<SesionGitHub | null>(null);

  useEffect(() => {
    let active = true;
    const params = new URLSearchParams(window.location.search);
    const codigo = params.get("error");
    queueMicrotask(() => {
      if (active && codigo) {
        setError(ERRORES[codigo] ?? "No se pudo completar el inicio de sesión con GitHub.");
      }
    });

    request("/auth/github/me", { method: "GET" })
      .then((body) => {
        if (active && esSesionGitHub(body)) setSesion(body);
      })
      .catch(() => {
        if (active) setSesion({ autenticado: false, usuario: null });
      });

    return () => {
      active = false;
    };
  }, []);

  function handleGitHubLogin() {
    setError("");
    setLoading(true);
    // El backend de autenticación vive en otro origen, no es una ruta de Next.
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    window.location.assign(`${API_URL}/auth/github/login`);
  }

  async function handleLogout() {
    setError("");
    setLoading(true);
    try {
      await request("/auth/github/logout", { method: "POST" });
      setSesion({ autenticado: false, usuario: null });
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "No se pudo cerrar la sesión.");
    } finally {
      setLoading(false);
    }
  }

  const autenticado = sesion?.autenticado === true;
  const usuario = sesion?.usuario;

  return (
    <main className="flex flex-1 items-center justify-center bg-canvas px-4 py-12">
      <div className="w-full max-w-sm rounded-card border border-line bg-surface p-8 shadow-card">
        <div className="mb-6 flex items-center gap-3">
          <span
            aria-hidden="true"
            className="flex size-10 items-center justify-center rounded-xl bg-brand-700 text-sm font-bold text-white"
          >
            IA
          </span>
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-brand-950">knowIA</h1>
            <p className="text-xs text-ink-muted">Plataforma de conocimiento</p>
          </div>
        </div>

        {autenticado ? (
          <>
            <p className="mb-2 text-sm text-ink-muted">Sesión iniciada con GitHub como</p>
            <p className="mb-6 text-sm font-medium text-brand-900">
              {usuario?.nombre || usuario?.login || "usuario de GitHub"}
              {usuario?.login ? (
                <span className="ml-1 font-normal text-ink-subtle">@{usuario.login}</span>
              ) : null}
            </p>
            <a
              href="/chat"
              className="mb-3 flex w-full items-center justify-center rounded-lg bg-brand-700 px-3 py-2.5 text-sm font-medium text-white transition-colors hover:bg-brand-800"
            >
              Ir al chat
            </a>
            <button
              type="button"
              onClick={handleLogout}
              disabled={loading}
              className="flex w-full items-center justify-center rounded-lg border border-line-strong bg-surface px-3 py-2.5 text-sm font-medium text-ink-muted transition-colors hover:border-brand-300 hover:text-brand-800 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {loading ? "Cerrando sesión..." : "Cerrar sesión"}
            </button>
          </>
        ) : (
          <>
            <p className="mb-6 text-sm text-ink-muted">
              Conecta tu cuenta de GitHub para acceder a la plataforma y usar los modelos de
              Copilot.
            </p>

            {error && (
              <p role="alert" className="mb-4 rounded-lg bg-danger-surface px-3 py-2 text-sm text-danger">
                {error}
              </p>
            )}

            <button
              type="button"
              onClick={handleGitHubLogin}
              disabled={loading}
              className="flex w-full items-center justify-center gap-2.5 rounded-lg bg-brand-700 px-3 py-2.5 text-sm font-medium text-white transition-colors hover:bg-brand-800 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <svg
                aria-hidden="true"
                viewBox="0 0 24 24"
                className="size-5 fill-current"
              >
                <path
                  fillRule="evenodd"
                  clipRule="evenodd"
                  d="M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.53 1.032 1.53 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0112 6.844c.85.004 1.705.115 2.504.337 1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.019 10.019 0 0022 12.017C22 6.484 17.522 2 12 2z"
                />
              </svg>
              {loading ? "Conectando con GitHub..." : "Continuar con GitHub"}
            </button>
          </>
        )}
      </div>
    </main>
  );
}
