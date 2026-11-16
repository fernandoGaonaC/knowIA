export type MessageBlock = {
  type: "text" | "mermaid";
  content: string;
};

export function splitMessageContent(content: string): MessageBlock[] {
  const blocks: MessageBlock[] = [];
  const fences = /^[ \t]{0,3}(`{3,}|~{3,})[ \t]*([^\r\n]*)\r?\n([\s\S]*?)^[ \t]{0,3}\1[ \t]*(?:\r?\n|$)/gm;
  let offset = 0;

  for (const match of content.matchAll(fences)) {
    if (match[2].trim().toLowerCase() !== "mermaid") continue;
    const text = content.slice(offset, match.index);
    if (text.trim()) blocks.push({ type: "text", content: text });
    blocks.push({ type: "mermaid", content: match[3].trim() });
    offset = match.index + match[0].length;
  }

  const text = content.slice(offset);
  if (text.trim()) blocks.push({ type: "text", content: text });
  return blocks;
}
