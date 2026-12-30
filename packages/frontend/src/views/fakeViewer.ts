// The viewer for a PDF that most browsers have, and the stand-in for one in a test has not.

/** Let the browser of a test have such a viewer, or take it away again. */
export function givePdfViewer(there: boolean) {
  Object.defineProperty(navigator, "pdfViewerEnabled", { value: there, configurable: true });
}
