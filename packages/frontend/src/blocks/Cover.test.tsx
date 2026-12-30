import {
  act,
  cleanup,
  createEvent,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { StrictMode, useState } from "react";
import { afterEach, expect, test } from "vitest";

import { Cover } from "./Cover";

afterEach(cleanup);

function Shown() {
  const [covered, setCovered] = useState(false);
  const [text, setText] = useState("");
  return (
    <>
      <textarea
        aria-label="Task"
        value={text}
        onChange={(changed) => {
          setText(changed.target.value);
        }}
        onKeyDown={() => {
          setCovered(true);
        }}
      />
      {covered && (
        <Cover title="Your session ended" lead="Sign in again.">
          <form tabIndex={-1}>
            <input aria-label="Password" />
          </form>
          <button
            type="button"
            onClick={() => {
              setCovered(false);
            }}
          >
            Go on
          </button>
        </Cover>
      )}
    </>
  );
}

function cover() {
  render(
    <StrictMode>
      <Shown />
    </StrictMode>,
  );
  const task = screen.getByLabelText("Task");
  fireEvent.change(task, { target: { value: "count the fees" } });
  task.focus();
  fireEvent.keyDown(task, { key: "a" });
  return screen.getByRole<HTMLDialogElement>("dialog", { name: "Your session ended" });
}

test("a cover stands above the page as a window of the browser and takes the focus", () => {
  const dialog = cover();
  expect(dialog.open).toBe(true);
  expect(within(dialog).getByRole("heading").textContent).toBe("Your session ended");
  expect(dialog.querySelector(".lead")?.textContent).toBe("Sign in again.");
  expect(document.activeElement).toBe(within(dialog).getByLabelText("Password"));
});

test("a person cannot close a cover", async () => {
  const dialog = cover();
  const escape = createEvent("cancel", dialog, { cancelable: true });
  fireEvent(dialog, escape);
  expect(escape.defaultPrevented).toBe(true);
  // A browser can close it all the same. Then it is there again at once.
  await act(async () => {
    dialog.close();
    await Promise.resolve();
  });
  expect(dialog.open).toBe(true);
  expect(document.activeElement).toBe(within(dialog).getByLabelText("Password"));
});

test("the page is as it was when the cover goes, with its text and its focus", () => {
  cover();
  fireEvent.click(screen.getByRole("button", { name: "Go on" }));
  expect(screen.queryByRole("dialog")).toBeNull();
  const task = screen.getByLabelText<HTMLTextAreaElement>("Task");
  expect(task.value).toBe("count the fees");
  expect(document.activeElement).toBe(task);
});
