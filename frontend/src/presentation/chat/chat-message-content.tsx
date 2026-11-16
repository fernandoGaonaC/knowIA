import { MermaidDiagram } from "./mermaid-diagram";
import { splitMessageContent } from "./message-content";

export function ChatMessageContent({ content }: { content: string }) {
  return (
    <div className="min-w-0 space-y-3">
      {splitMessageContent(content).map((block, index) => (
        block.type === "mermaid" ? (
          <MermaidDiagram key={index} code={block.content} />
        ) : (
          <p
            key={index}
            className="whitespace-pre-wrap break-words text-sm leading-7 [overflow-wrap:anywhere]"
          >
            {block.content}
          </p>
        )
      ))}
    </div>
  );
}
