import { lazy, Suspense } from "react";
import { MarkdownBoundary } from "./markdown-boundary";
import { MermaidDiagram } from "./mermaid-diagram";
import { splitMessageContent } from "./message-content";

const ChatMarkdown = lazy(() =>
  import("./chat-markdown").then((module) => ({ default: module.ChatMarkdown })),
);

function TextFallback({ content }: { content: string }) {
  return (
    <p className="whitespace-pre-wrap text-sm leading-7">{content}</p>
  );
}

export function ChatMessageContent({ content }: { content: string }) {
  return (
    <div className="min-w-0 space-y-3">
      {splitMessageContent(content).map((block, index) => (
        block.type === "mermaid" ? (
          <MermaidDiagram key={index} code={block.content} />
        ) : (
          <div key={index} className="break-words [overflow-wrap:anywhere]">
            <MarkdownBoundary fallback={<TextFallback content={block.content} />}>
              <Suspense fallback={<TextFallback content={block.content} />}>
                <ChatMarkdown content={block.content} />
              </Suspense>
            </MarkdownBoundary>
          </div>
        )
      ))}
    </div>
  );
}
