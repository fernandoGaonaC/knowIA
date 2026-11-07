import type { Metadata } from "next";
import { DocumentosForm } from "@/src/presentation/documentos/documentos-form";

export const metadata: Metadata = { title: "Documentos | knowIA" };

export default function DocumentosPage() {
  return <DocumentosForm />;
}
