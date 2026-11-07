import type { ChatGateway, ChatObserver } from "@/src/domain/chat";

export function crearConexionChat(gateway: ChatGateway) {
  return (observer: ChatObserver) => {
    const connection = gateway.connect(observer);
    return {
      send(content: string) {
        const message = content.trim();
        if (!message || message.length > 4000) {
          throw new Error("Escribe un mensaje de hasta 4000 caracteres.");
        }
        connection.send(message);
      },
      close: () => connection.close(),
    };
  };
}
