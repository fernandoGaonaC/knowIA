export type DocumentoUpload = {
  archivo: File;
  areas: string;
};

export interface DocumentosRepository {
  subir(documento: DocumentoUpload): Promise<void>;
}
