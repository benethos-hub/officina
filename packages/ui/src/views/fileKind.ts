/** The kinds that the server tells files by, in words. */
const WORDS = new Map([
  ["text/plain", "text"],
  ["text/markdown", "Markdown text"],
  ["text/csv", "CSV table"],
  ["text/html", "web page"],
  ["application/json", "JSON data"],
  ["application/pdf", "PDF"],
  [
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "Word document",
  ],
  [
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "Excel table",
  ],
  [
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "PowerPoint slides",
  ],
  ["image/png", "PNG picture"],
  ["image/jpeg", "JPEG picture"],
  ["image/gif", "GIF picture"],
  ["image/svg+xml", "SVG picture"],
  ["application/zip", "ZIP archive"],
]);

/** The server gives this kind to a file whose ending it does not know. */
const UNKNOWN = "application/octet-stream";

/** Say the kind of a file in words, or null when nobody knows it. */
export function sayKind(kind: string): string | null {
  return kind === UNKNOWN ? null : (WORDS.get(kind) ?? kind);
}
