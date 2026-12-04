/** Campos reales del payload que escribe el pipeline RAG del backend. */
export const CAMPOS_PAYLOAD = {
  archivo: "fuente",
  chunk: "chunk_index",
  texto: "texto",
} as const;

export type EstadoColeccion = "green" | "yellow" | "grey" | "red";

export type ResumenColeccion = {
  nombre: string;
  puntos: number;
  vectoresIndexados: number;
  estado: EstadoColeccion;
  errorOptimizador: string | null;
  dimensiones: number[];
  vectoresConNombre: string[];
  distancia: string | null;
};

export type PuntoResumen = {
  id: string;
  payload: Record<string, unknown>;
};

export type PaginaPuntos = {
  puntos: PuntoResumen[];
  siguienteOffset: string | null;
};

export type ConteoArchivo = {
  archivo: string;
  cantidad: number;
};

export type NodoGrafo = {
  id: string;
  archivo: string;
  chunk: number | null;
  score: number;
  texto: string;
};

export type EnlaceGrafo = {
  source: string;
  target: string;
  score: number;
};

export type RespuestaGrafo = {
  centro: string;
  nodos: NodoGrafo[];
  enlaces: EnlaceGrafo[];
};

export type RespuestaError = {
  error: string;
};
