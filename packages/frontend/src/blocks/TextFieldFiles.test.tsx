import { readFileSync } from "node:fs";
import { join } from "node:path";

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, expect, test, vi } from "vitest";

import type { HeldFile } from "./FileAtField";
import { TextField } from "./TextField";

const send = vi.fn();
const add = vi.fn<(files: File[]) => void>();
const remove = vi.fn<(id: string) => void>();

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

const PHOTO: HeldFile = { id: "a", name: "sign.png", about: "412 kB", stands: "there" };
const PLAN: HeldFile = { id: "b", name: "plan.docx", about: "3.3 MB", stands: "sending" };
const LARGE: HeldFile = {
  id: "c",
  name: "film.mov",
  about: "80 MB",
  stands: { refused: "It is larger than 20 MB" },
};

function Field({ held = [], none, label = "To the agent" }: Partial<Props>) {
  const [text, setText] = useState("Look at this.");
  const files = { held, add, remove, ...(none === undefined ? {} : { none }) };
  return (
    <TextField
      label={label}
      text={text}
      change={setText}
      send={send}
      button="Send"
      most={100}
      files={files}
    />
  );
}

interface Props {
  held: HeldFile[];
  none: string;
  label: string;
}

function file(name: string): File {
  return new File(["x"], name);
}

function field(label = "To the agent") {
  return screen.getByLabelText<HTMLTextAreaElement>(label);
}

function names(): string[] {
  return add.mock.calls.map(([files]) => files.map((one) => one.name).join(" "));
}

test("a file comes with the plus, and the same one can be picked again", () => {
  render(<Field />);
  const picker = screen.getByLabelText<HTMLInputElement>("Files to add");
  const click = vi.spyOn(picker, "click");
  fireEvent.click(screen.getByRole("button", { name: "Add files" }));
  expect(click).toHaveBeenCalledOnce();
  fireEvent.change(picker, { target: { files: [file("sign.png"), file("plan.docx")] } });
  expect(names()).toEqual(["sign.png plan.docx"]);
  expect(picker.value).toBe("");
});

test("a pasted file is added, and a pasted text stays a text", () => {
  render(<Field />);
  const picture = { types: ["Files"], files: [file("picture.png")] };
  expect(fireEvent.paste(field(), { clipboardData: picture })).toBe(false);
  expect(names()).toEqual(["picture.png"]);
  // A table program puts both there. The browser pastes the text.
  const cells = { types: ["text/plain", "Files"], files: [file("cells.png")] };
  expect(fireEvent.paste(field(), { clipboardData: cells })).toBe(true);
  expect(fireEvent.paste(field(), { clipboardData: { types: ["text/plain"], files: [] } })).toBe(
    true,
  );
  expect(names()).toEqual(["picture.png"]);
});

test("files that are dropped anywhere on the page are added", () => {
  const { container } = render(<Field />);
  const given = { types: ["Files"], files: [file("sign.png")] };
  expect(fireEvent.dragOver(window, { dataTransfer: given })).toBe(false);
  expect(container.querySelector(".writebox")?.className).toBe("writebox withfiles dropping");
  expect(screen.getByText("Let go to add the files to your text.")).toBeTruthy();
  expect(fireEvent.drop(window, { dataTransfer: given })).toBe(false);
  expect(names()).toEqual(["sign.png"]);
  expect(container.querySelector(".writebox")?.className).toBe("writebox withfiles");
  // A text that is dragged is nothing for the field.
  expect(fireEvent.drop(window, { dataTransfer: { types: ["text/plain"], files: [] } })).toBe(true);
  expect(names()).toEqual(["sign.png"]);
});

test("the words at a drop go when the files leave the window", () => {
  render(<Field />);
  fireEvent.dragOver(window, { dataTransfer: { types: ["Files"], files: [] } });
  // Over another part of the page they are still held.
  fireEvent(window, new MouseEvent("dragleave", { relatedTarget: document.body }));
  expect(screen.getByText("Let go to add the files to your text.")).toBeTruthy();
  fireEvent(window, new MouseEvent("dragleave", { relatedTarget: null }));
  expect(screen.queryByText("Let go to add the files to your text.")).toBeNull();
});

test("a drop belongs to the newest field of a page alone", () => {
  render(
    <>
      <Field label="A task" />
      <Field label="An answer" />
    </>,
  );
  fireEvent.drop(window, { dataTransfer: { types: ["Files"], files: [file("sign.png")] } });
  expect(names()).toEqual(["sign.png"]);
  // After the newest one is gone, the other one takes them.
  cleanup();
  render(<Field label="A task" />);
  fireEvent.drop(window, { dataTransfer: { types: ["Files"], files: [file("plan.docx")] } });
  expect(names()).toEqual(["sign.png", "plan.docx"]);
});

test("each file has a card that says how it stands and takes it away", () => {
  render(<Field held={[{ ...PHOTO, picture: "blob:1" }, PLAN, LARGE]} />);
  const cards = screen.getByRole("list", { name: "Files that go with the text" });
  const said = [...cards.querySelectorAll(".what")].map((one) => one.textContent);
  expect(said).toEqual([
    "sign.png412 kB",
    "plan.docx3.3 MB, on its way",
    "film.mov80 MB. It is larger than 20 MB",
  ]);
  expect(cards.querySelector("img")?.getAttribute("src")).toBe("blob:1");
  const endings = [...cards.querySelectorAll(".ending")].map((one) => one.textContent);
  expect(endings).toEqual(["DOCX", "MOV"]);
  fireEvent.click(screen.getByRole("button", { name: "Take plan.docx away" }));
  expect(remove.mock.calls).toEqual([["b"]]);
});

test("the text waits until each file is at the server", () => {
  const { rerender } = render(<Field held={[PHOTO, PLAN]} />);
  const button = screen.getByRole<HTMLButtonElement>("button", { name: "Send" });
  expect(button.disabled).toBe(true);
  expect(screen.getByRole("status").textContent).toBe(
    "One file is on its way to the server. The text can go when it is there.",
  );
  fireEvent.keyDown(field(), { key: "Enter" });
  expect(send).not.toHaveBeenCalled();
  rerender(<Field held={[PHOTO, { ...PLAN, stands: "there" }]} />);
  expect(screen.queryByRole("status")).toBeNull();
  fireEvent.keyDown(field(), { key: "Enter" });
  expect(send).toHaveBeenCalledOnce();
});

test("a file that is not taken holds the text until it is gone", () => {
  const { rerender } = render(<Field held={[LARGE, PLAN]} />);
  expect(screen.getByRole("status").textContent).toBe(
    "film.mov cannot go along. Take it away, then send.",
  );
  rerender(<Field held={[LARGE, { ...LARGE, id: "d", name: "film-2.mov" }]} />);
  expect(screen.getByRole("status").textContent).toBe(
    "2 files cannot go along. Take them away, then send.",
  );
  rerender(<Field held={[PLAN, { ...PLAN, id: "e" }]} />);
  expect(screen.getByRole("status").textContent).toBe(
    "2 files are on their way to the server. The text can go when they are there.",
  );
});

test("where no file can go along the field says why and stops a drop", () => {
  render(<Field none="This project keeps its files on a disk. No file can go along." />);
  const plus = screen.getByRole<HTMLButtonElement>("button", { name: /No file can go along/ });
  expect(plus.disabled).toBe(true);
  const given = { types: ["Files"], files: [file("sign.png")] };
  fireEvent.dragOver(window, { dataTransfer: given });
  expect(screen.getByText(/keeps its files on a disk/)).toBeTruthy();
  // Not prevented, the browser would open the file in place of the page.
  expect(fireEvent.drop(window, { dataTransfer: given })).toBe(false);
  fireEvent.paste(field(), { clipboardData: given });
  expect(add).not.toHaveBeenCalled();
});

test("a field without files leaves a drop to the page", () => {
  render(
    <TextField label="A task" text="" change={vi.fn()} send={send} button="Send" most={100} />,
  );
  const given = { types: ["Files"], files: [file("sign.png")] };
  expect(fireEvent.drop(window, { dataTransfer: given })).toBe(true);
});

test("a field asks for a width, so that a long button goes below it in a narrow window", () => {
  // The import of a style sheet is empty in a test, so the file is read. Nothing has a width
  // here. What the rules ask for is known all the same.
  const rules = readFileSync(join(import.meta.dirname, "textfield.css"), "utf-8");
  render(
    <>
      <style>{rules}</style>
      <Field />
    </>,
  );
  const field = screen.getByLabelText("To the agent");
  expect(getComputedStyle(field).flexBasis).toMatch(/[1-9]\d+px/);
  const line = field.parentElement;
  expect(line !== null && getComputedStyle(line).flexWrap).toBe("wrap");
});
