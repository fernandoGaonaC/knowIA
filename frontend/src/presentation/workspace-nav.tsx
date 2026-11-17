import Link from "next/link";

export function WorkspaceNav() {
  return (
    <nav
      aria-label="Navegación principal"
      className="mb-8 flex flex-wrap items-center gap-1 border-b border-line pb-3 text-sm"
    >
      <Link
        href="/"
        className="mr-auto flex items-center gap-2 rounded-lg py-2 pr-3 text-lg font-semibold tracking-tight text-brand-900"
      >
        <span
          aria-hidden="true"
          className="flex size-8 items-center justify-center rounded-lg bg-brand-700 text-xs font-bold text-white"
        >
          IA
        </span>
        knowIA
      </Link>
      <Link
        href="/chat"
        className="rounded-lg px-3 py-2 text-ink-muted transition-colors hover:bg-brand-50 hover:text-brand-800"
      >
        Chat
      </Link>
      <Link
        href="/documentos"
        className="rounded-lg px-3 py-2 text-ink-muted transition-colors hover:bg-brand-50 hover:text-brand-800"
      >
        Documentos
      </Link>
      <Link
        href="/colaboradores"
        className="rounded-lg px-3 py-2 text-ink-muted transition-colors hover:bg-brand-50 hover:text-brand-800"
      >
        Colaboradores
      </Link>
    </nav>
  );
}
