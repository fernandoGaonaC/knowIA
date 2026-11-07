import type { ChatGateway } from "@/src/domain/chat";
import { API_URL } from "./http";

export const chatWebSocket: ChatGateway = {
  connect(observer) {
    observer.onStatus("connecting");
    const url = new URL(`${API_URL}/chat/ws`);
    url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
    const socket = new WebSocket(url);
    let closed = false;
    socket.onopen = () => { if (!closed) observer.onStatus("connected"); };
    socket.onmessage = (event) => {
      if (!closed && typeof event.data === "string") observer.onMessage(event.data);
    };
    socket.onerror = () => {
      if (!closed) observer.onError("No se pudo comunicar con el chat.");
    };
    socket.onclose = () => {
      if (!closed) observer.onStatus("disconnected");
    };
    return {
      send(content) {
        if (closed || socket.readyState !== WebSocket.OPEN) {
          throw new Error("El chat no está conectado. Intenta reconectar.");
        }
        socket.send(content);
      },
      close() {
        closed = true;
        socket.close();
      },
    };
  },
};
