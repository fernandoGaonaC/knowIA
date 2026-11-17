import assert from "node:assert/strict";
import test from "node:test";
import { normalizeMermaidCode, splitMessageContent } from "./message-content.ts";

test("mantiene los mensajes sin diagramas", () => {
  const content = "Respuesta [1].\n\nFuentes: manual.md";
  assert.deepEqual(splitMessageContent(content), [{ type: "text", content }]);
});

test("separa el diagrama del texto y las fuentes", () => {
  assert.deepEqual(
    splitMessageContent("Texto [1].\n```mermaid\nflowchart TD\nA-->B\n```\nFuentes [1]."),
    [
      { type: "text", content: "Texto [1].\n" },
      { type: "mermaid", content: "flowchart TD\nA-->B" },
      { type: "text", content: "Fuentes [1]." },
    ],
  );
});

test("admite varios diagramas, CRLF y etiquetas en mayúsculas", () => {
  assert.deepEqual(
    splitMessageContent("```MERMAID\r\nA-->B\r\n```\r\nTexto\r\n~~~mermaid\r\nB-->C\r\n~~~"),
    [
      { type: "mermaid", content: "A-->B" },
      { type: "text", content: "Texto\r\n" },
      { type: "mermaid", content: "B-->C" },
    ],
  );
});

test("conserva otros bloques de código sin interpretar su contenido", () => {
  const content = "````text\n```mermaid\nA-->B\n```\n````";
  assert.deepEqual(splitMessageContent(content), [{ type: "text", content }]);
});

test("conserva un bloque incompleto como texto y detecta uno vacío", () => {
  const content = "```mermaid\nA-->B";
  assert.deepEqual(splitMessageContent(content), [{ type: "text", content }]);
  assert.deepEqual(
    splitMessageContent("```mermaid\n```"),
    [{ type: "mermaid", content: "" }],
  );
});

test("normaliza el diagrama de Actas de Entrega con flechas partidas y etiqueta sin cerrar", () => {
  const raw = `flowchart TD
  Inicio[Planificación]
  --> Orquestador[Validación]
  Orquestador -->|"Sí"
  Entrega[Entrega de actualizaciones]
  Entrega --> Monitoreo[Monitoreo posterior al lanzamiento]
  Monitoreo --> Fin[Actas de Entrega firmadas]`;

  assert.equal(
    normalizeMermaidCode(raw),
    `flowchart TD
  Inicio["Planificación"] --> Orquestador["Validación"]
  Orquestador -->|"Sí"| Entrega["Entrega de actualizaciones"]
  Entrega --> Monitoreo["Monitoreo posterior al lanzamiento"]
  Monitoreo --> Fin["Actas de Entrega firmadas"]`,
  );
});

test("normaliza etiquetas con paréntesis, flechas simples y encabezados faltantes", () => {
  const raw = `A[Validación (QA)] ->|Sí B{¿Aprobado (1)?}`;
  assert.equal(
    normalizeMermaidCode(raw),
    `flowchart TD\nA["Validación (QA)"] -->|"Sí"| B{"¿Aprobado (1)?"}`,
  );
});
