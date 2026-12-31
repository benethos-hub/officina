import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { ProjectFile } from "../api/types";
import { Content, FakeServer, aFile, settle } from "../live/fakeServer";
import { addressesOf } from "../live/files";
import { givePdfViewer } from "./fakeViewer";
import { Preview } from "./Preview";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  givePdfViewer(false);
});

const FILES = "/api/projects/parking/files";
const SAVED = "saved=2026-01-02T03%3A04%3A05Z";

/** Open the preview of a file whose content is given, or that the server does not have. */
async function open(file: ProjectFile, content?: string, close = vi.fn()) {
  const address = `${FILES}/${file.name}/content?version=${String(file.version)}&${SAVED}`;
  if (content !== undefined) server.gives.set(address, new Content(content));
  render(<Preview file={file} at={addressesOf("parking", file)} close={close} />);
  await settle();
  const dialog = screen.getByRole("dialog", { name: `Preview of ${file.name}` });
  return { address, dialog, inside: within(dialog) };
}

test("the window names the file and has its download", async () => {
  const close = vi.fn();
  const { dialog, inside } = await open(
    aFile("fees.csv", { version: 2 }),
    "day;fee\n1;2",
    close,
  );
  expect(dialog.querySelector(".caption .what")?.textContent).toBe(
    "fees.csvCSV table, 2.3 kB, version 2",
  );
  const download = inside.getByRole("link", { name: "Download fees.csv" });
  expect(download.getAttribute("href")).toBe(`${FILES}/fees.csv/content?version=2`);
  expect(close).not.toHaveBeenCalled();
  fireEvent.keyDown(dialog, { key: "Escape" });
  expect(close).toHaveBeenCalledOnce();
});

test("a text stands there with its lines, and a web page is the text it is made of", async () => {
  const { dialog } = await open(aFile("page.html", { kind: "text/html" }), "<h1>A</h1>\n<p>");
  expect(dialog.querySelector("pre")?.textContent).toBe("<h1>A</h1>\n<p>");
  expect(dialog.querySelector("h1")).toBeNull();
  // It is all of it, so nothing is said.
  expect(dialog.querySelector(".hint")).toBeNull();
  // The window is as high as the text needs.
  expect(dialog.classList.contains("fills")).toBe(false);
});

test("a Markdown text is formatted, and a link in it can be used", async () => {
  const text = "# Fees\n\nSee [the rules](https://rules.example/yard).";
  const { inside } = await open(aFile("report.md", { kind: "text/markdown" }), text);
  expect(inside.getByRole("heading", { name: "Fees" })).toBeTruthy();
  expect(inside.getByRole("link", { name: "the rules" }).getAttribute("href")).toBe(
    "https://rules.example/yard",
  );
});

test("of a long text the beginning is shown, and the window says so", async () => {
  const file = aFile("cars.log", { kind: "text/plain", size: 3_000_000 });
  const { dialog, inside } = await open(file, "a".repeat(200_001));
  expect(dialog.querySelector("pre")?.textContent).toHaveLength(200_000);
  expect(
    inside.getByText(
      "This is the beginning, 200 kB of 3 MB. Download the file for the rest.",
    ),
  ).toBeTruthy();
});

test("a picture takes the room there is, and a drawing grows to it", async () => {
  const photo = await open(aFile("photo.jpg", { kind: "image/jpeg" }));
  expect(photo.dialog.classList.contains("fills")).toBe(true);
  const picture = photo.inside.getByAltText("photo.jpg");
  expect([picture.getAttribute("src"), picture.className]).toEqual([photo.address, ""]);
  // The page asks for no picture itself, the browser does that.
  expect(server.asked).toEqual([]);
  fireEvent.error(picture);
  expect(photo.dialog.querySelector(".notshown")?.textContent).toBe(
    "JPGThis page cannot show the file. Download it to open it.",
  );
  cleanup();
  const plan = await open(aFile("plan.svg", { kind: "image/svg+xml" }));
  expect(plan.inside.getByAltText("plan.svg").className).toBe("scales");
});

test("a text that holds none and one that is gone say that the page cannot show them", async () => {
  const words = "This page cannot show the file. Download it to open it.";
  const data = await open(aFile("data.txt", { kind: "text/plain" }), "a\0b");
  expect(data.inside.getByText(words)).toBeTruthy();
  cleanup();
  const gone = await open(aFile("gone.txt", { kind: "text/plain" }));
  expect(gone.inside.getByText(words)).toBeTruthy();
});

test("a PDF is loaded and given to the viewer of the browser", async () => {
  givePdfViewer(true);
  const made: Blob[] = [];
  const given = vi.fn();
  URL.createObjectURL = (content: Blob) => {
    made.push(content);
    return "blob:one";
  };
  URL.revokeObjectURL = given;
  const file = aFile("fees.pdf", { kind: "application/pdf" });
  const { dialog, inside } = await open(file, "%PDF-1.7");
  expect(dialog.classList.contains("fills")).toBe(true);
  expect(inside.getByTitle("fees.pdf").getAttribute("src")).toBe("blob:one");
  expect(made.map(({ type }) => type)).toEqual(["application/pdf"]);
  cleanup();
  expect(given).toHaveBeenCalledWith("blob:one");
  const gone = await open(aFile("gone.pdf", { kind: "application/pdf" }));
  expect(gone.inside.getByText(/^This page cannot show the file/)).toBeTruthy();
});

test("the window says that a file is on its way", () => {
  givePdfViewer(true);
  server.gives.set(`${FILES}/a.txt/content?version=1&${SAVED}`, new Content("a"));
  const text = aFile("a.txt", { kind: "text/plain" });
  render(<Preview file={text} at={addressesOf("parking", text)} close={vi.fn()} />);
  expect(screen.getByText("The file is loading.")).toBeTruthy();
  cleanup();
  const pdf = aFile("a.pdf", { kind: "application/pdf" });
  render(<Preview file={pdf} at={addressesOf("parking", pdf)} close={vi.fn()} />);
  expect(screen.getByText("The file is loading.")).toBeTruthy();
});
