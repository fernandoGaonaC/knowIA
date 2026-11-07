import type { ColaboradoresRepository } from "@/src/domain/colaboradores";
import { request } from "./http";

export const colaboradoresHttp: ColaboradoresRepository = {
  async registrar(datos) {
    const body = await request("/usuarios/", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(datos),
    });
    if (!body || typeof body !== "object" || !("usuario" in body)) {
      throw new Error("Respuesta de registro inválida.");
    }
    const usuario = body.usuario;
    if (!usuario || typeof usuario !== "object" ||
      !("id" in usuario) || typeof usuario.id !== "number" ||
      !("nombre" in usuario) || typeof usuario.nombre !== "string" ||
      !("email" in usuario) || typeof usuario.email !== "string") {
      throw new Error("Respuesta de registro inválida.");
    }
    return { id: usuario.id, nombre: usuario.nombre, email: usuario.email };
  },
};
