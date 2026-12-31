import type { SignColour } from "../blocks/LetterSign";

/** What a page can show of a file: the picture itself or the text in it. */
export type LookOfFile = "picture" | "text";

interface Kind {
  words: string;
  /** The colour of its sign. People know most of them from other programs. */
  colour: SignColour;
  /** Left out for a kind that no page can show. */
  look?: LookOfFile;
}

const PDF = "application/pdf";
const OFFICE = "application/vnd.openxmlformats-officedocument";

/** The kinds that the server tells files by. */
const KINDS = new Map<string, Kind>([
  ["text/plain", { words: "text", colour: "grey", look: "text" }],
  ["text/markdown", { words: "Markdown text", colour: "petrol", look: "text" }],
  ["text/csv", { words: "CSV table", colour: "green", look: "text" }],
  ["text/html", { words: "web page", colour: "petrol", look: "text" }],
  ["application/json", { words: "JSON data", colour: "grey", look: "text" }],
  [PDF, { words: "PDF", colour: "red" }],
  [`${OFFICE}.wordprocessingml.document`, { words: "Word document", colour: "blue" }],
  [`${OFFICE}.spreadsheetml.sheet`, { words: "Excel table", colour: "green" }],
  [
    `${OFFICE}.presentationml.presentation`,
    { words: "PowerPoint slides", colour: "orange" },
  ],
  ["image/png", { words: "PNG picture", colour: "violet", look: "picture" }],
  ["image/jpeg", { words: "JPEG picture", colour: "violet", look: "picture" }],
  ["image/gif", { words: "GIF picture", colour: "violet", look: "picture" }],
  ["image/webp", { words: "WebP picture", colour: "violet", look: "picture" }],
  ["image/svg+xml", { words: "SVG picture", colour: "violet", look: "picture" }],
  ["application/zip", { words: "ZIP archive", colour: "brown" }],
]);

/** The server gives this kind to a file whose ending it does not know. */
const UNKNOWN = "application/octet-stream";

/** Say the kind of a file in words, or null when nobody knows it. */
export function sayKind(kind: string): string | null {
  return kind === UNKNOWN ? null : (KINDS.get(kind)?.words ?? kind);
}

export function colourOf(kind: string): SignColour {
  return KINDS.get(kind)?.colour ?? "grey";
}

/** What a page can show of a file, or null when it has its sign alone. */
export function lookOf(kind: string): LookOfFile | null {
  return KINDS.get(kind)?.look ?? null;
}

/**
 * What a window of its own shows of a file. That can also be a PDF, with the viewer that
 * most browsers have. Null means that there is no preview.
 */
export function previewOf(kind: string, unknownAsText = false): LookOfFile | "pages" | null {
  if (kind === PDF) return navigator.pdfViewerEnabled ? "pages" : null;
  return lookOf(kind) ?? (unknownAsText && kind === UNKNOWN ? "text" : null);
}
