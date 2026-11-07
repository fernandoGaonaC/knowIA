import type { Metadata } from "next";
import { ChatView } from "@/src/presentation/chat/chat-view";

export const metadata: Metadata = { title: "Chat | knowIA" };

export default function ChatPage() {
  return <ChatView />;
}
