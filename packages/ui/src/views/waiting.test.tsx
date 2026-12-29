import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "../App";
import type { WaitingForPerson } from "../api/types";
import { FakeServer, aQuestion, join, settle, tell } from "../live/fakeServer";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

const IN_A_THREAD = {
  place: 2,
  thread_id: "cars",
  thread: "Count cars",
  project_id: "parking",
  project: "parking",
};
const COMMAND = aQuestion("a", {
  ...IN_A_THREAD,
  agent: "engineer",
  question: null,
  command: {
    step: 3,
    call_id: "call",
    command: "rm -r build \u202e",
    reason: "It deletes.",
  },
});

async function open(...waiting: WaitingForPerson[]) {
  server.gives.set("/api/waiting", waiting);
  window.location.hash = "#/waiting";
  render(<App />);
  await join();
}

function page() {
  return within(screen.getByRole("main"));
}

function entries(): HTMLElement[] {
  return page().queryAllByRole("article");
}

async function press(name: string) {
  fireEvent.click(page().getByRole("button", { name }));
  await settle();
}

test("nothing waits", async () => {
  await open();
  expect(page().getByText("Nothing waits for you.")).toBeTruthy();
});

test("each entry leads to its run", async () => {
  await open(COMMAND, aQuestion("b"));
  const ways = entries().map((entry) =>
    within(entry)
      .getAllByRole("link")
      .map((link) => [link.textContent, link.getAttribute("href")]),
  );
  expect(ways).toEqual([
    [
      ["parking", "#/projects/parking"],
      ["Count cars", "#/threads/cars"],
      ["Run 2", "#/runs/a"],
    ],
    [["Run: task b", "#/runs/b"]],
  ]);
  expect(entries()[0]?.textContent).toContain("rm -r build \\u{202e}");
  expect(entries()[0]?.textContent).toContain("It deletes.");
});

test.each([
  ["Allow", "allow"],
  ["Refuse", "refuse"],
])("a command is decided on with %s", async (button, verdict) => {
  await open(COMMAND);
  await press(button);
  expect(server.sent).toEqual([
    {
      method: "POST",
      path: "/api/agents/agent%20of%20a/verdict",
      body: { step: 3, call_id: "call", verdict },
    },
  ]);
  // Nobody decides twice while the entry is still there.
  expect(page().getByRole<HTMLButtonElement>("button", { name: button }).disabled).toBe(
    true,
  );
  server.gives.set("/api/waiting", []);
  await tell({ what: "waiting" });
  expect(entries()).toHaveLength(0);
});

test("a question is answered while another one arrives", async () => {
  await open(aQuestion("b"));
  const field = page().getByLabelText<HTMLTextAreaElement>("Answer");
  fireEvent.change(field, { target: { value: "The first." } });
  server.gives.set("/api/waiting", [aQuestion("b"), COMMAND, aQuestion("c")]);
  await tell({ what: "waiting" });
  expect(entries()).toHaveLength(3);
  // What was written stays.
  expect(field.value).toBe("The first.");
  const [first] = entries();
  if (first === undefined) throw new Error("The entry is missing.");
  fireEvent.click(within(first).getByRole("button", { name: "Send the answer" }));
  await settle();
  expect(server.sent.map((one) => one.body)).toEqual([{ answer: "The first." }]);
});

test("an answer that is refused says why and stays", async () => {
  await open(aQuestion("b", { agent_id: "b" }));
  const detail = "The agent has no question.";
  server.answers.set("/api/agents/b/answer", { status: 409, body: { detail } });
  fireEvent.change(page().getByLabelText("Answer"), { target: { value: "One." } });
  await press("Send the answer");
  expect(page().getByRole("alert").textContent).toContain(detail);
  expect(page().getByLabelText<HTMLTextAreaElement>("Answer").value).toBe("One.");
});
