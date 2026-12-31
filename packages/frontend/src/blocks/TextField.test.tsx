import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, expect, test, vi } from "vitest";

import { TextField } from "./TextField";

afterEach(cleanup);

const send = vi.fn();

afterEach(() => {
  send.mockClear();
});

function Field(props: {
  sending?: boolean;
  failed?: string;
  inCard?: boolean;
  barred?: string;
}) {
  const [text, setText] = useState("");
  return (
    <TextField
      label="To the coordinator"
      placeholder="Tell it."
      text={text}
      change={setText}
      send={send}
      button="Send"
      most={100}
      hint="It runs after the ones in line."
      {...props}
    >
      <button type="button">Add it to wait</button>
    </TextField>
  );
}

function field() {
  return screen.getByLabelText<HTMLTextAreaElement>("To the coordinator");
}

function write(text: string) {
  fireEvent.change(field(), { target: { value: text } });
}

test("Enter sends, and Shift and Enter begin a new line", () => {
  render(<Field />);
  write("Count the cars.");
  // Not prevented, so the browser adds the line.
  expect(fireEvent.keyDown(field(), { key: "Enter", shiftKey: true })).toBe(true);
  expect(send).not.toHaveBeenCalled();
  expect(fireEvent.keyDown(field(), { key: "Enter" })).toBe(false);
  expect(send).toHaveBeenCalledOnce();
  expect(fireEvent.keyDown(field(), { key: "a" })).toBe(true);
  expect(send).toHaveBeenCalledOnce();
});

test("Enter that ends a composed word sends nothing", () => {
  render(<Field />);
  write("Count");
  fireEvent.keyDown(field(), { key: "Enter", isComposing: true });
  expect(send).not.toHaveBeenCalled();
});

test("the button sends, and an empty text is not sent by either way", () => {
  render(<Field />);
  const button = screen.getByRole<HTMLButtonElement>("button", { name: "Send" });
  expect(button.disabled).toBe(true);
  write("  ");
  expect(button.disabled).toBe(true);
  // Enter adds no line to an empty text either.
  expect(fireEvent.keyDown(field(), { key: "Enter" })).toBe(false);
  expect(send).not.toHaveBeenCalled();
  write("Count the cars.");
  fireEvent.click(button);
  expect(send).toHaveBeenCalledOnce();
});

test("nothing is sent while a request is under way, and a refusal is said", () => {
  render(<Field sending failed="The thread is closed." />);
  write("Count the cars.");
  fireEvent.keyDown(field(), { key: "Enter" });
  expect(send).not.toHaveBeenCalled();
  expect(screen.getByRole<HTMLButtonElement>("button", { name: "Send" }).disabled).toBe(true);
  expect(screen.getByRole("alert").textContent).toBe("The thread is closed.");
});

test.each([false, true])("a text that is barred stays and says why (in a card: %s)", (inCard) => {
  const { rerender } = render(<Field inCard={inCard} />);
  write("Count the cars.");
  rerender(<Field inCard={inCard} barred="Nobody takes it now." />);
  expect(screen.getByRole("status").textContent).toBe("Nobody takes it now.");
  expect(screen.queryByText(/Enter sends/)).toBeNull();
  fireEvent.keyDown(field(), { key: "Enter" });
  expect(screen.getByRole<HTMLButtonElement>("button", { name: "Send" }).disabled).toBe(true);
  expect(send).not.toHaveBeenCalled();
  expect(field().value).toBe("Count the cars.");
});

test("the field grows with its text", () => {
  render(<Field />);
  vi.spyOn(field(), "scrollHeight", "get").mockReturnValue(54);
  write("one\ntwo");
  expect(field().style.height).toBe("54px");
});

test("a frame around the text needs room too, or a scroll bar shows", () => {
  render(<Field inCard />);
  vi.spyOn(field(), "scrollHeight", "get").mockReturnValue(33);
  vi.spyOn(field(), "clientHeight", "get").mockReturnValue(33);
  vi.spyOn(field(), "offsetHeight", "get").mockReturnValue(35);
  write("one");
  expect(field().style.height).toBe("35px");
});

test("the field names its keys, its limit and its further buttons", () => {
  const { container } = render(<Field />);
  expect(container.querySelector(".hint")?.textContent).toBe(
    "Enter sends. Shift and Enter begin a new line. It runs after the ones in line.",
  );
  expect(field().maxLength).toBe(100);
  expect(field().placeholder).toBe("Tell it.");
  expect(screen.getByRole("button", { name: "Add it to wait" })).toBeTruthy();
  const files = screen.getByRole<HTMLButtonElement>("button", { name: /Add a file/ });
  expect(files.disabled).toBe(true);
});

test("inside a card the field has no button for files and no words on the keys", () => {
  const { container } = render(<Field inCard />);
  expect(screen.queryByRole("button", { name: /Add a file/ })).toBeNull();
  expect(container.querySelector(".hint")).toBeNull();
  write("A tab.");
  fireEvent.keyDown(field(), { key: "Enter" });
  expect(send).toHaveBeenCalledOnce();
});
