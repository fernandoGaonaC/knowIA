import type { ChatGateway, ChatSource } from "@/src/domain/chat";
import { API_URL } from "./http";

type ServerMessage =
  | { type: "answer"; content: string; sources?: ChatSource[] }
  | { type: "error"; message: string }
  | { type: "status"; message: string };

function isServerMessage(value: unknown): value is ServerMessage {
  if (!value || typeof value !== "object") return false;
  const type = (value as { type?: unknown }).type;
  return type === "answer" || type === "error" || type === "status";
}

export const chatWebSocket: ChatGateway = {
  connect(observer) {
    observer.onStatus("connecting");
    const url = new URL(`${API_URL}/chat/ws`);
    url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
    const socket = new WebSocket(url);
    let closed = false;
    socket.onopen = () => { if (!closed) observer.onStatus("connected"); };
    socket.onmessage = (event) => {
      if (closed || typeof event.data !== "string") return;
      let parsed: unknown;
      try {
        parsed = JSON.parse(event.data);
      } catch {
        observer.onMessage({ content: event.data, sources: [] });
        return;
      }
      if (!isServerMessage(parsed)) return;
      if (parsed.type === "answer") {
        observer.onMessage({
          content: parsed.content,
          sources: parsed.sources ?? [],
        });
      } else if (parsed.type === "status") {
        observer.onProgress?.(parsed.message);
      } else if (parsed.type === "error") {
        observer.onError(parsed.message);
      }
    };
    socket.onerror = () => {
      if (!closed) observer.onError("No se pudo comunicar con el chat.");
    };
    socket.onclose = (event) => {
      if (closed) return;
      if (event.code === 4401) {
        observer.onAuthRequired?.();
        observer.onError("Tu sesión de GitHub expiró. Vuelve a iniciar sesión.");
      }
      observer.onStatus("disconnected");
    };
    return {
      send(content) {
        if (closed || socket.readyState !== WebSocket.OPEN) {
          throw new Error("El chat no está conectado. Intenta reconectar.");
        }
        socket.send(JSON.stringify({ question: content }));
      },
      close() {
        closed = true;
        socket.close();
      },
    };
  },
};
