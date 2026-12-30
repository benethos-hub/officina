import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { ProjectFile } from "../api/types";
import { FakeSight } from "../blocks/fakeSight";
import { Content, FakeServer, aFile, settle } from "../live/fakeServer";
import { givePdfViewer } from "./fakeViewer";
import { FileCards } from "./FileCards";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  givePdfViewer(false);
  FakeSight.open = true;
});

const FILES = "/api/projects/parking/files";
const SAVED = "saved=2026-01-02T03%3A04%3A05Z";
const WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";

interface Options {
  onDisk?: boolean;
  withThread?: boolean;
}

async function show(files: ProjectFile[], options: Options = {}) {
  const { onDisk = false, withThread = false } = options;
  render(
    <FileCards
      label="Files of run 1"
      projectId="parking"
      files={files}
      onDisk={onDisk}
      withThread={withThread}
    />,
  );
  await settle();
}

/** The cards in their order. */
function cards(): HTMLElement[] {
  const all = screen.getByRole("group", { name: "Files of run 1" });
  return [...all.querySelectorAll<HTMLElement>(".exhibit")];
}

function card(name: string): HTMLElement {
  const found = cards().find((one) => within(one).queryByText(name) !== null);
  if (found === undefined) throw new Error(`there is no card of ${name}`);
  return found;
}

/** Say what a card shows above the name, or what sign stands before it. */
function lookOf(name: string): string {
  const one = card(name);
  const picture = one.querySelector("img")?.getAttribute("src");
  const text = one.querySelector(".textlook")?.textContent;
  const sign = one.querySelector(".lettersign")?.textContent;
  return picture ?? text ?? `the sign ${String(sign)}`;
}

function at(day: number): Partial<ProjectFile> {
  return { saved_at: `2026-01-0${String(day)}T00:00:00Z` };
}

test("a file has a card with its name, its kind, its size and a download", async () => {
  const kind = { kind: WORD, size: 43_000 };
  await show([aFile("offer.docx", { ...kind, version: 2 }), aFile("a.bin", { kind: "x/y" })]);
  const offer = within(card("offer.docx"));
  expect(offer.getByText("Word document, 43 kB, version 2")).toBeTruthy();
  const download = offer.getByRole("link", { name: "Download offer.docx" });
  expect(download.getAttribute("href")).toBe(`${FILES}/offer.docx/content?version=2`);
  expect(download.hasAttribute("download")).toBe(true);
  expect(download.textContent).toBe("Download");
  // Of these two nobody can see more than what kind they are. There is no preview.
  expect(screen.queryByRole("button")).toBeNull();
  expect(lookOf("offer.docx")).toBe("the sign DOCX");
  expect(lookOf("a.bin")).toBe("the sign BIN");
  expect(server.asked).toEqual([]);
});

test("a picture is shown itself, and the time of saving stands in its address", async () => {
  await show([
    aFile("plan.svg", { kind: "image/svg+xml", version: 3 }),
    aFile("photo.jpg", { kind: "image/jpeg" }),
  ]);
  expect(lookOf("plan.svg")).toBe(`${FILES}/plan.svg/content?version=3&${SAVED}`);
  expect(lookOf("photo.jpg")).toBe(`${FILES}/photo.jpg/content?version=1&${SAVED}`);
  const picture = card("plan.svg").querySelector("img");
  if (picture === null) throw new Error("there is no picture");
  fireEvent.error(picture);
  expect(lookOf("plan.svg")).toBe("the sign SVG");
  expect(within(card("plan.svg")).getByRole("link", { name: /^Download/ })).toBeTruthy();
});

test("a text shows its beginning, and a Markdown text is formatted", async () => {
  server.gives.set(`${FILES}/report.md/content?version=1&${SAVED}`, new Content("# Fees\n\nTwo."));
  server.gives.set(
    `${FILES}/page.html/content?version=1&${SAVED}`,
    new Content("<h1>Fees</h1>\n<script>alert(1)</script>"),
  );
  server.gives.set(`${FILES}/empty.txt/content?version=1&${SAVED}`, new Content(" \n"));
  await show([
    aFile("report.md", { kind: "text/markdown" }),
    aFile("page.html", { kind: "text/html" }),
    aFile("empty.txt", { kind: "text/plain" }),
    aFile("gone.txt", { kind: "text/plain" }),
  ]);
  // Nothing in it is a heading of the page or a link, since nobody can use it.
  expect(card("report.md").querySelector(".look h3")?.textContent).toBe("Fees");
  expect(card("report.md").querySelector(".look h3")?.closest("[inert]")).toBeTruthy();
  // A web page is the text that it is made of.
  expect(card("page.html").querySelector("pre")?.textContent).toBe(
    "<h1>Fees</h1>\n<script>alert(1)</script>",
  );
  expect(card("page.html").querySelector("h1, script")).toBeNull();
  expect(lookOf("empty.txt")).toBe("The file is empty.");
  // This one could not be loaded.
  expect(lookOf("gone.txt")).toBe("the sign TXT");
});

test("a text is loaded when its card comes near", async () => {
  FakeSight.open = false;
  const address = `${FILES}/fees.csv/content?version=1&${SAVED}`;
  server.gives.set(address, new Content("day;fee"));
  await show([aFile("fees.csv")]);
  expect(server.asked).toEqual([]);
  FakeSight.see();
  await settle();
  expect(server.asked).toEqual([address]);
  expect(lookOf("fees.csv")).toBe("day;fee");
});

test("cards that show something stand before those with a sign alone", async () => {
  await show([
    aFile("offer.docx", { kind: WORD, ...at(1) }),
    aFile("plan.png", { kind: "image/png", ...at(2) }),
    aFile("fees.pdf", { kind: "application/pdf", ...at(3) }),
  ]);
  const lists = screen.getAllByRole("list");
  expect(lists.map((list) => list.textContent)).toEqual([
    "plan.pngPNG picture, 2.3 kBPreviewDownload",
    "DOCXoffer.docxWord document, 2.3 kBDownloadPDFfees.pdfPDF, 2.3 kBDownload",
  ]);
});

test("a name has one card, with the newest version of it", async () => {
  const ofThread = { run_id: "r", thread_id: "cars", thread: "Cars" };
  await show(
    [
      aFile("fees.pdf", { kind: "application/pdf", version: 3, ...at(3), ...ofThread }),
      aFile("fees.pdf", { kind: "application/pdf", version: 2, ...at(2) }),
      aFile("plan.docx", { kind: WORD, ...at(1), ...ofThread, by_coordinator: true }),
    ],
    { withThread: true },
  );
  expect(cards().map((one) => one.querySelector("strong")?.textContent)).toEqual([
    "plan.docx",
    "fees.pdf",
  ]);
  const fees = within(card("fees.pdf"));
  expect(fees.getByText("PDF, 2.3 kB, version 3")).toBeTruthy();
  expect(fees.getByText(/^From the thread/).textContent).toBe("From the thread Cars");
  expect(fees.getByRole("link", { name: "Cars" }).getAttribute("href")).toBe("#/threads/cars");
  // Whose turn it is saved this one itself.
  expect(within(card("plan.docx")).queryByText(/^From the thread/)).toBeNull();
});

test("four files have a card, and the older ones stand in a list that unfolds", async () => {
  const files = [6, 1, 2, 3, 4, 5].map((day) =>
    aFile(`part-${String(day)}.zip`, { kind: "application/zip", ...at(day) }),
  );
  await show(files);
  expect(cards().map((one) => one.querySelector("strong")?.textContent)).toEqual([
    "part-3.zip",
    "part-4.zip",
    "part-5.zip",
    "part-6.zip",
  ]);
  const fold = screen.getByText("2 more files").parentElement;
  if (fold === null) throw new Error("nothing folds");
  const more = within(within(fold).getByRole("list", { name: "More files of run 1" }));
  expect(more.getAllByRole("link").map((one) => one.textContent)).toEqual([
    "part-1.zip",
    "part-2.zip",
  ]);
  expect(within(fold).getByRole("link", { name: "results" }).getAttribute("href")).toBe(
    "#/projects/parking/results",
  );
  cleanup();
  await show(files.slice(0, 5));
  expect(screen.getByText("1 more file")).toBeTruthy();
});

test("files on a disk have their sign, and nothing is loaded or handed out", async () => {
  await show(
    [
      aFile("plan.png", { kind: "image/png", size: 999 }),
      aFile("report.md", { kind: "text/markdown", version: 2 }),
    ],
    { onDisk: true },
  );
  expect(lookOf("plan.png")).toBe("the sign PNG");
  expect(lookOf("report.md")).toBe("the sign MD");
  expect(card("plan.png").textContent).toBe(
    "PNGplan.pngPNG picture, 999 bytes, on the disk of the project",
  );
  expect(screen.queryByRole("link")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
  expect(server.asked).toEqual([]);
});

test("the button for the preview and a click on the look open the same window", async () => {
  await show([aFile("plan.png", { kind: "image/png" })]);
  const button = within(card("plan.png")).getByRole("button", { name: "Preview plan.png" });
  button.focus();
  fireEvent.click(button);
  const dialog = screen.getByRole("dialog", { name: "Preview of plan.png" });
  expect(within(dialog).getByAltText("plan.png").getAttribute("src")).toBe(
    `${FILES}/plan.png/content?version=1&${SAVED}`,
  );
  fireEvent.keyDown(dialog, { key: "Escape" });
  expect(screen.queryByRole("dialog")).toBeNull();
  // Whoever uses the keyboard goes on where they were.
  expect(document.activeElement).toBe(button);
  const look = card("plan.png").querySelector(".look");
  if (look === null) throw new Error("there is no look");
  fireEvent.click(look);
  fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Close" }));
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("a PDF has a preview where the browser has a viewer for it", async () => {
  givePdfViewer(true);
  await show([aFile("fees.pdf", { kind: "application/pdf" })]);
  expect(lookOf("fees.pdf")).toBe("the sign PDF");
  expect(screen.getByRole("button", { name: "Preview fees.pdf" }).textContent).toBe("Preview");
});

test("a window stays open while the run saves more files", async () => {
  givePdfViewer(true);
  const pdf = aFile("fees.pdf", { kind: "application/pdf", ...at(1) });
  const cards = (files: ProjectFile[]) => (
    <FileCards label="Files" projectId="parking" files={files} onDisk={false} />
  );
  const { rerender } = render(cards([pdf]));
  fireEvent.click(screen.getByRole("button", { name: "Preview fees.pdf" }));
  await settle();
  rerender(cards([pdf, aFile("plan.png", { kind: "image/png", ...at(2) })]));
  expect(screen.getByRole("dialog", { name: "Preview of fees.pdf" })).toBeTruthy();
});
