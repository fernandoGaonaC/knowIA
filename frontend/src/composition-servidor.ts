import "server-only";

import { crearGestionDocumentos } from "./application/gestionar-documentos";
import { qdrantDocumentos } from "./infrastructure/qdrant";

/** Casos de uso que requieren acceso directo al servidor (Qdrant). */
export const gestionarDocumentos = crearGestionDocumentos(qdrantDocumentos);
