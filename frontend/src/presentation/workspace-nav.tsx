import Link from "next/link";

export function WorkspaceNav() {
  return (
    <nav aria-label="Navegación principal" className="mb-8 flex flex-wrap items-center gap-5 border-b border-foreground/10 pb-4 text-sm">
      <Link href="/" className="mr-auto text-xl font-semibold">knowIA</Link>
      <Link href="/chat" className="hover:underline">Chat</Link>
      <Link href="/documentos" className="hover:underline">Documentos</Link>
      <Link href="/colaboradores" className="hover:underline">Colaboradores</Link>
    </nav>
  );
}
