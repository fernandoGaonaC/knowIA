export const API_URL = (
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"
).replace(/\/+$/, "");

export async function request(path: string, options: RequestInit): Promise<unknown> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...options,
      // Garantiza que la cookie HttpOnly de GitHub viaje en todas las peticiones.
      credentials: "include",
    });
  } catch {
    throw new Error("No se pudo conectar con el servidor.");
  }
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    if (body && typeof body === "object" && "detail" in body) {
      if (typeof body.detail === "string") throw new Error(body.detail);
      if (Array.isArray(body.detail)) {
        const message = body.detail.map((issue) => {
          if (issue && typeof issue === "object" && "msg" in issue) return String(issue.msg);
          return "Datos inválidos.";
        }).join(" ");
        throw new Error(message);
      }
    }
    throw new Error(`El servidor respondió con error ${response.status}.`);
  }
  return body;
}
