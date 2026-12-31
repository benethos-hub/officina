import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "../App";
import { FakeServer, aProject, aRunOf, aThread, join, settle } from "../live/fakeServer";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
  server.gives.set("/api/projects/parking", aProject("parking"));
  server.answers.set("/api/files/fees.csv", { status: 201, body: { id: "f1" } });
  URL.createObjectURL = () => "blob:picture";
  URL.revokeObjectURL = vi.fn();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

async function open(address: string) {
  window.location.hash = address;
  render(<App />);
  await join();
}

function page() {
  return within(screen.getByRole("main"));
}

const FEES = new File(["a;b"], "fees.csv", { type: "text/csv" });

async function pick(...files: File[]) {
  fireEvent.change(page().getByLabelText("Files to add"), { target: { files } });
  await settle();
}

async function write(field: string, text: string, button: string) {
  fireEvent.change(page().getByRole("textbox", { name: field }), { target: { value: text } });
  fireEvent.click(page().getByRole("button", { name: button }));
  await settle();
}

function giveThread() {
  server.gives.set("/api/threads/cars", aThread("cars"));
  server.gives.set("/api/threads/cars/runs", [aRunOf("cars", 1, { state: "finished" })]);
}

test("the next task of a thread names the files that go with it", async () => {
  giveThread();
  await open("#/threads/cars");
  await pick(FEES);
  expect(server.sent).toEqual([{ method: "POST", path: "/api/files/fees.csv", body: FEES }]);
  expect(page().getByText(/The files become attachments of the project\./)).toBeTruthy();
  await write("The next task", "Add up the fees.", "Add the task");
  expect(server.sent[1]).toEqual({
    method: "POST",
    path: "/api/threads/cars/runs",
    body: { task: "Add up the fees.", let_line_go_on: false, attachments: ["f1"] },
  });
  expect(page().queryByRole("list", { name: "Files that go with the text" })).toBeNull();
  expect(page().queryByText(/The files become attachments/)).toBeNull();
});

test("a thread of a project with its files on a disk takes no file with a task", async () => {
  server.gives.set("/api/projects/parking", aProject("parking", { files_at: "disk" }));
  giveThread();
  await open("#/threads/cars");
  const plus = page().getByRole<HTMLButtonElement>("button", { name: /lie on a disk/ });
  expect(plus.disabled).toBe(true);
  expect(page().queryByRole("button", { name: "Add files" })).toBeNull();
});
