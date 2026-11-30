export type ChatSource = {
  index: number;
  source: string;
  area: string;
  chunk: number;
  score: number;
};

export type ChatReply = {
  content: string;
  sources: ChatSource[];
};

export type Message = {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: ChatSource[];
};

export type ChatStatus = "connecting" | "connected" | "disconnected";

export type ChatObserver = {
  onMessage(reply: ChatReply): void;
  onStatus(status: ChatStatus): void;
  onError(message: string): void;
  onProgress?(message: string): void;
  onAuthRequired?(): void;
};

export interface ChatConnection {
  send(content: string): void;
  close(): void;
}

export interface ChatGateway {
  connect(observer: ChatObserver): ChatConnection;
}
