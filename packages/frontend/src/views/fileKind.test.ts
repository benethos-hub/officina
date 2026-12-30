import { afterEach, expect, test } from "vitest";

import { givePdfViewer } from "./fakeViewer";
import { colourOf, lookOf, previewOf, sayKind } from "./fileKind";

afterEach(() => {
  givePdfViewer(false);
});

test("the kind of a file is said in words", () => {
  expect(sayKind("text/csv")).toBe("CSV table");
  expect(
    sayKind("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
  ).toBe("Excel table");
  // A later server can know more kinds.
  expect(sayKind("audio/ogg")).toBe("audio/ogg");
  // The ending in the name says more than this kind does.
  expect(sayKind("application/octet-stream")).toBeNull();
});

test("a page shows pictures and texts, and a sign for everything else", () => {
  for (const kind of ["image/png", "image/jpeg", "image/gif", "image/webp", "image/svg+xml"]) {
    expect(lookOf(kind)).toBe("picture");
  }
  for (const kind of ["text/plain", "text/markdown", "text/csv", "text/html", "application/json"]) {
    expect(lookOf(kind)).toBe("text");
  }
  // A page does not know whether the browser can show a picture of another kind.
  for (const kind of ["application/pdf", "application/zip", "image/tiff", "a/b"]) {
    expect(lookOf(kind)).toBeNull();
  }
  expect(colourOf("application/pdf")).toBe("red");
  expect(colourOf("a/b")).toBe("grey");
});

test("a window shows a PDF too, where the browser has a viewer for it", () => {
  expect(previewOf("image/png")).toBe("picture");
  expect(previewOf("text/csv")).toBe("text");
  expect(previewOf("application/zip")).toBeNull();
  expect(previewOf("application/pdf")).toBeNull();
  givePdfViewer(true);
  expect(previewOf("application/pdf")).toBe("pages");
});
