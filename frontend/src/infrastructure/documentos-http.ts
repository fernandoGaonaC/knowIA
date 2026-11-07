import type { DocumentosRepository } from "@/src/domain/documentos";
import { request } from "./http";

export const documentosHttp: DocumentosRepository = {
  async subir({ archivo, areas }) {
    const body = new FormData();
    body.append("file", archivo);
    body.append("areas", areas);
    const result = await request("/documentos/", { method: "POST", body });
    if (!result || typeof result !== "object" || !("status" in result) || result.status !== "ok") {
      throw new Error("Respuesta de carga inválida.");
    }
  },
};
