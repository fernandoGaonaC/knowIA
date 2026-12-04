"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { conectarChat } from "@/src/composition";
import type { ChatConnection, ChatStatus, Message } from "@/src/domain/chat";
import { ChatMessageContent } from "./chat-message-content";
import { ElapsedTime } from "./elapsed-time";

const suggestions = [
  { title: "Resume un documento", prompt: "Resume los puntos principales de los documentos que cargué." },
  { title: "Busca un dato", prompt: "Busca en mis documentos información sobre..." },
  { title: "Compara fuentes", prompt: "¿Qué documentos hablan de...? Compara lo que dicen." },
];

const CLIENT_TIMEOUT_MS = 120_000;

export function ChatView() {
  const router = useRouter();
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const conversationRef = useRef<HTMLDivElement>(null);
  const connectionRef = useRef<ChatConnection | null>(null);
  const [status, setStatus] = useState<ChatStatus>("connecting");
  const [error, setError] = useState("");
  const [waiting, setWaiting] = useState(false);
  const [progress, setProgress] = useState("");
  const [session, setSession] = useState(0);

  useEffect(() => {
    let active = true;
    let connection: ChatConnection | null = null;
    queueMicrotask(() => {
      if (!active) return;
      try {
        connection = conectarChat({
          onMessage(reply) {
            if (!active) return;
            setWaiting(false);
            setProgress("");
            setMessages((previous) => [
              ...previous,
              {
                id: crypto.randomUUID(),
                role: "assistant",
                content: reply.content,
                sources: reply.sources,
              },
            ]);
          },
          onStatus(value) {
            if (!active) return;
            setStatus(value);
            if (value === "disconnected") {
              setWaiting(false);
              setProgress("");
            }
          },
          onProgress(message) {
            if (!active) return;
            setProgress(message);
          },
          onAuthRequired() {
            if (!active) return;
            active = false;
            router.replace("/login");
          },
          onError(message) {
            if (!active) return;
            setWaiting(false);
            setProgress("");
            setError(message);
          },
        });
        connectionRef.current = connection;
      } catch {
        setStatus("disconnected");
        setError("No se pudo abrir la conexión con el chat.");
      }
    });
    return () => {
      active = false;
      connection?.close();
      connectionRef.current = null;
    };
  }, [session, router]);

  useEffect(() => {
    const conversation = conversationRef.current;
    if (conversation) {
      conversation.scrollTop = conversation.scrollHeight;
    }
  }, [messages, waiting]);

  useEffect(() => {
    if (!waiting) return;
    const timeout = window.setTimeout(() => {
      setWaiting(false);
      setProgress("");
      setError("La consulta tardó demasiado. Intenta de nuevo.");
      connectionRef.current?.close();
      connectionRef.current = null;
      setStatus("connecting");
      setSession((previous) => previous + 1);
    }, CLIENT_TIMEOUT_MS);
    return () => window.clearTimeout(timeout);
  }, [waiting]);

  function cancelWaiting() {
    if (!waiting) return;
    setWaiting(false);
    setProgress("");
    setMessages((previous) => [
      ...previous,
      {
        id: crypto.randomUUID(),
        role: "assistant",
        content: "Consulta cancelada.",
      },
    ]);
    // Cerrar el socket descarta la consulta en vuelo; si se mantuviera abierto,
    // el siguiente mensaje esperaría en cola a que termine la consulta actual.
    connectionRef.current?.close();
    connectionRef.current = null;
    setStatus("connecting");
    setSession((previous) => previous + 1);
  }

  function sendMessage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const content = draft.trim();
    if (!content || waiting) return;
    setError("");
    setWaiting(true);
    // Prepara el renderizador Markdown mientras el backend responde.
    void import("./chat-markdown");
    try {
      if (!connectionRef.current) throw new Error("El chat no está conectado.");
      connectionRef.current.send(content);
    } catch (error) {
      setWaiting(false);
      setError(error instanceof Error ? error.message : "No se pudo enviar el mensaje.");
      return;
    }
    setMessages((previous) => [
      ...previous,
      { id: crypto.randomUUID(), role: "user", content },
    ]);
    setDraft("");
    inputRef.current?.focus();
  }

  function newChat() {
    setMessages([]);
    setDraft("");
    setError("");
    setWaiting(false);
    setProgress("");
    connectionRef.current?.close();
    connectionRef.current = null;
    setStatus("connecting");
    setSession((previous) => previous + 1);
    inputRef.current?.focus();
  }

  return (
    <main className="flex h-dvh min-h-0 overflow-hidden bg-canvas text-ink">
      <aside className="hidden w-64 shrink-0 flex-col bg-brand-950 p-5 md:flex">
        <Link href="/" className="mb-9 flex items-center gap-2.5 text-xl font-semibold tracking-tight text-white">
          <span
            aria-hidden="true"
            className="flex size-9 items-center justify-center rounded-lg bg-white/10 text-xs font-bold text-white ring-1 ring-white/15"
          >
            IA
          </span>
          knowIA
        </Link>
        <button
          type="button"
          onClick={newChat}
          className="flex items-center justify-center gap-2 rounded-xl bg-white px-4 py-3 text-sm font-medium text-brand-900 transition-colors hover:bg-brand-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
        >
          <span aria-hidden="true" className="text-lg leading-none">+</span>
          Nueva conversación
        </button>

        <div className="mt-8">
          <p className="mb-3 text-xs font-medium uppercase tracking-widest text-brand-300">
            Espacio de trabajo
          </p>
          <nav aria-label="Espacio de trabajo" className="space-y-1 text-sm">
            <Link
              href="/chat"
              aria-current="page"
              className="block rounded-lg bg-white/10 px-3 py-2.5 font-medium text-white ring-1 ring-white/10"
            >
              Chat con knowIA
            </Link>
            <Link
              href="/documentos"
              className="block rounded-lg px-3 py-2.5 text-brand-200 transition-colors hover:bg-white/5 hover:text-white"
            >
              Mis documentos
            </Link>
          </nav>
        </div>

        <div className="mt-auto rounded-xl border border-white/10 bg-white/5 p-4">
          <p className="text-sm font-medium text-white">Tu espacio para las ideas</p>
          <p className="mt-2 text-xs leading-5 text-brand-200">
            Pregunta, explora y construye conocimiento en un solo lugar.
          </p>
        </div>
      </aside>

      <section aria-labelledby="chat-title" className="flex min-w-0 flex-1 flex-col bg-canvas">
        <header className="flex shrink-0 items-center justify-between gap-3 border-b border-line bg-surface px-4 py-4 sm:px-8">
          <div className="min-w-0">
            <h1 id="chat-title" className="font-semibold text-brand-950">Chat con knowIA</h1>
            <p role="status" className="mt-1 flex min-w-0 items-center gap-1.5 text-xs text-ink-subtle">
              <span
                aria-hidden="true"
                className={`size-1.5 rounded-full ${status === "connected" ? "bg-success" : status === "connecting" ? "bg-warning" : "bg-danger"}`}
              />
              {waiting ? (
                <>
                  <span className="min-w-0 truncate">{progress || "Analizando consulta..."}</span>
                  <ElapsedTime />
                </>
              ) : status === "connected" ? (
                "Conectado"
              ) : status === "connecting" ? (
                "Conectando..."
              ) : (
                "Desconectado"
              )}
            </p>
          </div>
          <div className="flex items-center gap-3">
            <span className="hidden rounded-full bg-brand-50 px-3 py-1 text-xs font-medium text-brand-700 ring-1 ring-brand-100 sm:inline-flex">
              RAG · GitHub Models + Qdrant
            </span>
            <Link href="/documentos" className="text-xs text-ink-muted hover:text-brand-800 hover:underline md:hidden">
              Documentos
            </Link>
            <button
              type="button"
              onClick={newChat}
              className="rounded-lg border border-line-strong bg-surface px-3 py-2 text-xs font-medium text-ink-muted transition-colors hover:border-brand-300 hover:text-brand-800 md:hidden"
            >
              Nuevo chat
            </button>
          </div>
        </header>

        <div ref={conversationRef} className="min-h-0 flex-1 overflow-y-auto overscroll-contain">
          {messages.length === 0 && !waiting ? (
            <div className="mx-auto flex min-h-full w-full max-w-3xl flex-col items-center justify-center px-5 py-10 text-center sm:px-8">
              <div
                aria-hidden="true"
                className="mb-6 flex size-16 items-center justify-center rounded-2xl border border-brand-100 bg-brand-50 text-xl font-semibold text-brand-700"
              >
                IA
              </div>
              <p className="mb-2 text-sm font-medium text-brand-700">Bienvenido a knowIA</p>
              <h2 className="text-3xl font-semibold tracking-tight text-brand-950 sm:text-4xl">
                ¿Qué quieres descubrir hoy?
              </h2>
              <p className="mt-4 max-w-md text-sm leading-6 text-ink-muted">
                Este es tu espacio para hacer preguntas, desarrollar ideas y encontrar nuevas perspectivas.
              </p>
              <div className="mt-9 grid w-full gap-3 sm:grid-cols-3">
                {suggestions.map((suggestion) => (
                  <button
                    key={suggestion.title}
                    type="button"
                    onClick={() => {
                      setDraft(suggestion.prompt);
                      inputRef.current?.focus();
                    }}
                    className="rounded-2xl border border-line bg-surface p-4 text-left shadow-card transition-colors hover:border-brand-300 hover:bg-brand-50/50 focus-visible:outline-2 focus-visible:outline-brand-600"
                  >
                    <span className="text-sm font-medium text-brand-900">{suggestion.title}</span>
                    <span className="mt-2 block text-xs leading-5 text-ink-muted">{suggestion.prompt}</span>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div role="log" aria-label="Mensajes de la conversación" aria-live="polite" aria-relevant="additions" className="mx-auto w-full max-w-3xl space-y-6 px-4 py-8 sm:px-8">
              {messages.map((message) => (
                <div key={message.id} className={`flex gap-3 ${message.role === "user" ? "flex-row-reverse" : ""}`}>
                  <div
                    aria-hidden="true"
                    className={`flex size-9 shrink-0 items-center justify-center rounded-xl text-xs font-semibold ${
                      message.role === "user"
                        ? "bg-brand-100 text-brand-800"
                        : "border border-brand-100 bg-brand-50 text-brand-700"
                    }`}
                  >
                    {message.role === "user" ? "Tú" : "IA"}
                  </div>
                  <div
                    className={`min-w-0 max-w-[85%] rounded-2xl px-4 py-3 ${
                      message.role === "user"
                        ? "bg-brand-700 text-white"
                        : "border border-line bg-surface shadow-card"
                    }`}
                  >
                    <p className={`mb-1 text-xs font-medium ${message.role === "user" ? "text-white/75" : "text-ink-subtle"}`}>
                      {message.role === "user" ? "Tú" : "knowIA · Documentos"}
                    </p>
                    {message.role === "assistant" ? (
                      <ChatMessageContent content={message.content} />
                    ) : (
                      <p className="whitespace-pre-wrap break-words text-sm leading-7 [overflow-wrap:anywhere]">{message.content}</p>
                    )}
                    {message.role === "assistant" && message.sources && message.sources.length > 0 && (
                      <div className="mt-3 border-t border-line pt-2">
                        <p className="text-xs font-medium text-ink-subtle">Fuentes</p>
                        <ul className="mt-1 space-y-1">
                          {message.sources.map((source) => (
                            <li
                              key={`${source.index}-${source.source}-${source.chunk}`}
                              className="break-words text-xs leading-5 text-ink-muted"
                            >
                              <span className="font-medium text-brand-700">[{source.index}]</span>{" "}
                              {source.source} · {source.area || "sin área"} · fragmento {source.chunk + 1}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                </div>
              ))}
              {waiting && (
                <div className="flex gap-3">
                  <div aria-hidden="true" className="flex size-9 shrink-0 items-center justify-center rounded-xl border border-brand-100 bg-brand-50 text-xs font-semibold text-brand-700">
                    IA
                  </div>
                  <div className="rounded-2xl border border-line bg-surface px-4 py-3 shadow-card">
                    <p className="mb-1 text-xs font-medium text-ink-subtle">knowIA · Documentos</p>
                    <p className="text-sm leading-7 text-ink-muted">
                      {progress || "Buscando en los documentos..."}
                      <ElapsedTime className="ml-1 text-xs text-ink-subtle" />
                    </p>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        <footer className="shrink-0 border-t border-line bg-canvas px-4 pb-4 pt-4 sm:px-8">
          {error && <p role="alert" className="mx-auto mb-3 max-w-3xl rounded-lg bg-danger-surface px-3 py-2 text-sm text-danger">{error}</p>}
          {status === "disconnected" && (
            <button type="button" onClick={() => {
              setError("");
              setWaiting(false);
              setProgress("");
              setStatus("connecting");
              setSession((previous) => previous + 1);
            }} className="mx-auto mb-3 block rounded-lg border border-line-strong bg-surface px-4 py-2 text-sm font-medium text-ink-muted transition-colors hover:border-brand-300 hover:text-brand-800">
              Reconectar
            </button>
          )}
          <form onSubmit={sendMessage} className="mx-auto flex w-full max-w-3xl items-end gap-3 rounded-2xl border border-line-strong bg-surface p-3 shadow-card transition-colors focus-within:border-brand-500 focus-within:ring-2 focus-within:ring-brand-500/15">
            <label htmlFor="chat-message" className="sr-only">Escribe tu mensaje</label>
            <textarea
              ref={inputRef}
              id="chat-message"
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                  event.preventDefault();
                  event.currentTarget.form?.requestSubmit();
                }
              }}
              rows={2}
              maxLength={4000}
              placeholder="Escribe tu mensaje..."
              aria-describedby="chat-help"
              className="max-h-40 min-h-12 flex-1 resize-none bg-transparent px-1 py-2 text-sm leading-6 text-ink outline-none placeholder:text-ink-subtle/70"
            />
            {waiting ? (
              <button
                type="button"
                onClick={cancelWaiting}
                aria-label="Cancelar consulta"
                title="Cancelar consulta"
                className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-brand-700 text-white transition-colors hover:bg-brand-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
              >
                <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24">
                  <rect x="7" y="7" width="10" height="10" rx="2" fill="currentColor" />
                </svg>
              </button>
            ) : (
              <button type="submit" disabled={!draft.trim() || status !== "connected"} aria-label="Enviar mensaje" className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-brand-700 text-white transition-colors hover:bg-brand-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600 disabled:cursor-not-allowed disabled:opacity-40">
                <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M12 19V5m-6 6 6-6 6 6" />
                </svg>
              </button>
            )}
          </form>
          <p id="chat-help" className="mx-auto mt-3 max-w-3xl text-center text-xs leading-5 text-ink-subtle">
            Las respuestas se basan en los documentos que subiste. Si la información no está en ellos, knowIA no la inventa. Enter para enviar · Shift + Enter para un salto de línea.
          </p>
        </footer>
      </section>
    </main>
  );
}
