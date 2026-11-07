export type Message = {
  id: string;
  role: "user" | "assistant";
  content: string;
};

export type ChatStatus = "connecting" | "connected" | "disconnected";

export type ChatObserver = {
  onMessage(content: string): void;
  onStatus(status: ChatStatus): void;
  onError(message: string): void;
};

export interface ChatConnection {
  send(content: string): void;
  close(): void;
}

export interface ChatGateway {
  connect(observer: ChatObserver): ChatConnection;
}
