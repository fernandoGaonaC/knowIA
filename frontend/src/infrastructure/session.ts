import "server-only";

import { cookies } from "next/headers";

const SESSION_COOKIE = "gh_session_token";
const API_URL = (
  process.env.API_URL ??
  process.env.NEXT_PUBLIC_API_URL ??
  "http://localhost:8000"
).replace(/\/+$/, "");

export class SessionCheckError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "SessionCheckError";
  }
}

/**
 * Comprueba la sesión de GitHub contra el backend existente.
 * Devuelve `false` sin sesión y lanza `SessionCheckError` si el backend
 * no responde, para no confundir un fallo de red con un usuario anónimo.
 */
export async function haySesion(): Promise<boolean> {
  const token = (await cookies()).get(SESSION_COOKIE)?.value?.trim();
  if (!token) return false;

  let respuesta: Response;
  try {
    respuesta = await fetch(`${API_URL}/auth/github/me`, {
      headers: { cookie: `${SESSION_COOKIE}=${token}` },
      cache: "no-store",
      signal: AbortSignal.timeout(8_000),
    });
  } catch {
    throw new SessionCheckError(
      "No se pudo verificar la sesión con el backend de knowIA.",
    );
  }

  if (respuesta.status >= 500) {
    throw new SessionCheckError(
      "El backend de knowIA no pudo verificar la sesión.",
    );
  }
  if (!respuesta.ok) return false;

  const cuerpo: unknown = await respuesta.json().catch(() => null);
  return (
    typeof cuerpo === "object" &&
    cuerpo !== null &&
    "autenticado" in cuerpo &&
    cuerpo.autenticado === true
  );
}
