import type { DocumentoUpload, DocumentosRepository } from "@/src/domain/documentos";

export function crearSubidaDocumento(repository: DocumentosRepository) {
  return async ({ archivo, areas }: DocumentoUpload) => {
    if (!areas.trim()) throw new Error("Indica el área del documento.");
    if (!/\.(pdf|docx|txt|md)$/i.test(archivo.name)) {
      throw new Error("Selecciona un archivo PDF, DOCX, TXT o MD.");
    }
    return repository.subir({ archivo, areas: areas.trim() });
  };
}
