export type MessageBlock = {
  type: "text" | "mermaid";
  content: string;
};

const KNOWN_DIAGRAM_HEADER =
  /^(?:flowchart|graph|sequenceDiagram|classDiagram|stateDiagram(?:-v2)?|erDiagram|gantt|pie|gitGraph|journey|mindmap|timeline|quadrantChart|requirementDiagram|C4Context|sankey-beta|xychart-beta|block-beta|packet-beta|kanban|architecture-beta)\b/i;

const FLOWCHART_HEADER = /^(?:flowchart|graph)\b/i;

const ARROW_PATTERN =
  "(?:-->|-\\.->|==>|---|--o|--x|<-->|--\\s+[^-\\n]+-->|-\\.\\s+[^.\\n]+\\.->|==\\s+[^=\\n]+==>|(?<![-.=<])->(?!>))";

const STARTS_WITH_ARROW = new RegExp(`^${ARROW_PATTERN}`);
const ENDS_WITH_ARROW_OR_LABEL = new RegExp(
  `${ARROW_PATTERN}(?:\\s*\\|[^|\\n]*\\|)?\\s*$`,
);

function fixFlowchartEdgePipes(line: string): string {
  // Close quoted edge labels missing closing pipe: -->|"Sí" -> -->|"Sí"|
  let out = line.replace(
    new RegExp(`(${ARROW_PATTERN})\\s*\\|"([^"\\n]*)"(?!\\s*\\|)`, "g"),
    '$1|"$2"|',
  );
  // Close unquoted edge labels followed by a node shape on the same line: -->|Sí Entrega[...] -> -->|"Sí"| Entrega[...]
  out = out.replace(
    new RegExp(
      `(${ARROW_PATTERN})\\s*\\|([^|"\\n]+?)\\s+([\\p{L}\\p{N}_-]+\\s*[\\[\\(\\{])`,
      "gu",
    ),
    (_, arrow: string, label: string, target: string) =>
      `${arrow}|"${label.trim()}"| ${target}`,
  );
  // Close unclosed edge labels at end of line: -->|Sí -> -->|"Sí"|
  out = out.replace(
    new RegExp(`(${ARROW_PATTERN})\\s*\\|([^|\\n]+)$`),
    (_, arrow: string, label: string) =>
      `${arrow}|"${label.trim().replace(/^"|"$/g, "")}"|`,
  );
  // Ensure existing edge labels between pipes are quoted to tolerate special characters
  out = out.replace(
    new RegExp(`(${ARROW_PATTERN})\\s*\\|\\s*"?([^"|\\n]+?)"?\\s*\\|`, "g"),
    (_, arrow: string, label: string) => `${arrow}|"${label.trim()}"|`,
  );
  return out;
}

function quoteFlowchartNodeLabels(line: string): string {
  let out = line;
  // Stadium node: Id([Label])
  out = out.replace(
    /([\p{L}\p{N}_-]+)\(\[\s*(?!")([^\]\n]+?)\s*\]\)/gu,
    (_, id: string, label: string) => `${id}(["${label.replace(/"/g, "'")}"])`,
  );
  // Cylinder node: Id[(Label)]
  out = out.replace(
    /([\p{L}\p{N}_-]+)\[\(\s*(?!")([^\)\n]+?)\s*\)\]/gu,
    (_, id: string, label: string) => `${id}[("${label.replace(/"/g, "'")}")]`,
  );
  // Circle node: Id((Label))
  out = out.replace(
    /([\p{L}\p{N}_-]+)\(\(\s*(?![("])([^\)\n]+?)\s*\)\)/gu,
    (_, id: string, label: string) => `${id}(("${label.replace(/"/g, "'")}"))`,
  );
  // Standard rectangle node: Id[Label] (supports internal [n] citations)
  out = out.replace(
    /([\p{L}\p{N}_-]+)\[\s*(?![\[(\/"\\])((?:[^\[\]\n]|\[\d+\])+?)\s*\]/gu,
    (_, id: string, label: string) => `${id}["${label.replace(/"/g, "'")}"]`,
  );
  // Decision diamond node: Id{Label}
  out = out.replace(
    /([\p{L}\p{N}_-]+)\{\s*(?![{"])([^\}\n]+?)\s*\}/gu,
    (_, id: string, label: string) => `${id}{"${label.replace(/"/g, "'")}"}`,
  );
  // Rounded node: Id(Label)
  out = out.replace(
    /([\p{L}\p{N}_-]+)\(\s*(?![(\["])([^\)\n]+?)\s*\)/gu,
    (_, id: string, label: string) => `${id}("${label.replace(/"/g, "'")}")`,
  );
  return out;
}

export function normalizeMermaidCode(raw: string): string {
  let code = raw.replace(/\r\n?/g, "\n").trim();
  const fenceMatch = code.match(
    /^(`{3,}|~{3,})[ \t]*(?:mermaid)?[ \t]*\n([\s\S]*?)\n[ \t]*\1[ \t]*$/i,
  );
  if (fenceMatch) {
    code = fenceMatch[2].trim();
  }
  code = code.replace(/^(?:`{3,}|~{3,})[ \t]*(?:mermaid)?[ \t]*\n?/i, "");
  code = code.replace(/\n?[ \t]*(?:`{3,}|~{3,})[ \t]*$/i, "");
  code = code.replace(/^mermaid[ \t]*\n/i, "").trim();
  if (!code) return "";

  const firstContentLine =
    code
      .split("\n")
      .find((line) => line.trim() && !line.trim().startsWith("%%"))
      ?.trim() ?? "";

  if (!KNOWN_DIAGRAM_HEADER.test(firstContentLine) && new RegExp(ARROW_PATTERN).test(code)) {
    code = `flowchart TD\n${code}`;
  }

  const headerLine =
    code
      .split("\n")
      .find((line) => line.trim() && !line.trim().startsWith("%%"))
      ?.trim() ?? "";

  if (!FLOWCHART_HEADER.test(headerLine)) {
    return code;
  }

  const joinedLines: string[] = [];
  let lastStatementIndex = -1;

  for (const rawLine of code.split("\n")) {
    const line = fixFlowchartEdgePipes(rawLine);
    const trimmed = line.trim();
    if (!trimmed) {
      joinedLines.push(line);
      continue;
    }
    if (trimmed.startsWith("%%")) {
      joinedLines.push(line);
      continue;
    }

    const isHeader = lastStatementIndex === -1 && FLOWCHART_HEADER.test(trimmed);
    if (
      !isHeader &&
      lastStatementIndex >= 0 &&
      (STARTS_WITH_ARROW.test(trimmed) ||
        ENDS_WITH_ARROW_OR_LABEL.test(joinedLines[lastStatementIndex].trim()))
    ) {
      joinedLines[lastStatementIndex] = fixFlowchartEdgePipes(
        `${joinedLines[lastStatementIndex].trimEnd()} ${trimmed}`,
      );
    } else {
      lastStatementIndex = joinedLines.length;
      joinedLines.push(line);
    }
  }

  if (
    lastStatementIndex >= 0 &&
    ENDS_WITH_ARROW_OR_LABEL.test(joinedLines[lastStatementIndex].trim())
  ) {
    joinedLines[lastStatementIndex] = joinedLines[lastStatementIndex]
      .replace(
        new RegExp(`\\s*${ARROW_PATTERN}(?:\\s*\\|[^|\\n]*\\|)?\\s*$`),
        "",
      )
      .trimEnd();
  }

  return joinedLines
    .map((line) => {
      const trimmed = line.trim();
      if (!trimmed || trimmed.startsWith("%%") || FLOWCHART_HEADER.test(trimmed)) {
        return line;
      }
      const withArrows = line.replace(/(?<![-.=<])->(?!>)/g, "-->");
      return quoteFlowchartNodeLabels(withArrows);
    })
    .join("\n");
}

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
