import Link from "next/link";
import { WorkspaceNav } from "@/src/presentation/workspace-nav";

const modules = [
  {
    href: "/colaboradores",
    title: "Colaboradores",
    description: "Registra y administra a las personas de tu organización.",
    tag: "Equipo",
  },
  {
    href: "/documentos",
    title: "Documentos",
    description: "Carga y organiza la base de conocimiento de la empresa.",
    tag: "Conocimiento",
  },
  {
    href: "/chat",
    title: "Chat",
    description: "Consulta a knowIA y obtén respuestas con fuentes.",
    tag: "Asistente",
  },
  {
    href: "/login",
    title: "Login",
    description: "Inicia sesión con tu GitHub App para usar los modelos de Copilot.",
    tag: "Acceso",
  },
];

export default function Home() {
  return (
    <main className="mx-auto w-full max-w-4xl flex-1 px-4 py-8 sm:px-6">
      <WorkspaceNav />

      <section className="rounded-card border border-line bg-surface p-8 shadow-card sm:p-10">
        <span className="inline-flex items-center gap-2 rounded-full bg-brand-50 px-3 py-1 text-xs font-medium text-brand-700">
          <span aria-hidden="true" className="size-1.5 rounded-full bg-brand-600" />
          Espacio de trabajo empresarial
        </span>
        <h1 className="mt-5 text-3xl font-semibold tracking-tight text-brand-950 sm:text-4xl">
          Bienvenido a knowIA
        </h1>
        <p className="mt-3 max-w-xl text-sm leading-6 text-ink-muted">
          Gestiona colaboradores, centraliza documentos y conversa con la base de conocimiento de tu
          organización en un solo lugar.
        </p>
      </section>

      <div className="mt-6 grid gap-4 sm:grid-cols-3">
        {modules.map((item) => (
          <Link
            key={item.href}
            href={item.href}
            className="group flex flex-col rounded-card border border-line bg-surface p-5 shadow-card transition-colors hover:border-brand-300 hover:shadow-raised"
          >
            <span className="text-xs font-medium uppercase tracking-widest text-ink-subtle">
              {item.tag}
            </span>
            <h2 className="mt-3 font-semibold text-brand-900">{item.title}</h2>
            <p className="mt-2 text-sm leading-6 text-ink-muted">{item.description}</p>
            <span
              aria-hidden="true"
              className="mt-4 text-sm font-medium text-brand-600 transition-transform group-hover:translate-x-1"
            >
              Abrir →
            </span>
          </Link>
        ))}
      </div>
    </main>
  );
}
