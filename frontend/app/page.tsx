import Link from "next/link";
import { WorkspaceNav } from "@/src/presentation/workspace-nav";

export default function Home() {
  return (
    <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-8">
      <WorkspaceNav />
      <h1 className="mt-12 text-4xl font-semibold tracking-tight">Bienvenido a knowIA</h1>
      <p className="mt-4 text-foreground/60">Gestiona colaboradores, sube documentos y conversa en tu espacio de trabajo.</p>
      <div className="mt-8 grid gap-4 sm:grid-cols-3">
        {[
          { href: "/colaboradores", title: "Colaboradores", description: "Registra nuevos colaboradores." },
          { href: "/documentos", title: "Documentos", description: "Carga tu base de conocimiento." },
          { href: "/chat", title: "Chat", description: "Conecta con el chat del servidor." },
        ].map((item) => (
          <Link key={item.href} href={item.href} className="rounded-2xl border border-foreground/10 p-5 hover:border-teal-600">
            <h2 className="font-semibold">{item.title}</h2>
            <p className="mt-2 text-sm leading-6 text-foreground/60">{item.description}</p>
          </Link>
        ))}
      </div>
    </main>
  );
}
