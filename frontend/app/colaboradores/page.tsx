import type { Metadata } from "next";
import { RegistroForm } from "@/src/presentation/colaboradores/registro-form";

export const metadata: Metadata = { title: "Colaboradores | knowIA" };

export default function ColaboradoresPage() {
  return <RegistroForm />;
}
