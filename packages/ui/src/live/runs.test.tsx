import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Run, RunState } from "../api/types";
import { App } from "../App";
import { FakeSocket, installFakeSocket } from "./fakeSocket";
import { mergeRun } from "./runs";

function run(id: string, state: RunState = "opened"): Run {
  return {
    id,
    task: `task ${id}`,
    state,
    thread_id: null,
    place: null,
    start_branch: null,
    start_commit: null,
    branch: null,
    commit: null,
    opened_at: "2026-01-02T03:04:05Z",
  };
}

test("a new run goes on top", () => {
  expect(mergeRun([run("b"), run("a")], run("c"))).toEqual([
    run("c"),
    run("b"),
    run("a"),
  ]);
});

test("a known run is replaced in its place", () => {
  const runs = [run("c"), run("b"), run("a")];
  expect(mergeRun(runs, run("b", "running"))).toEqual([
    run("c"),
    run("b", "running"),
    run("a"),
  ]);
  expect(runs[1]).toEqual(run("b"));
});

let answerWith: (answer: unknown, status?: number) => void;

beforeEach(() => {
  installFakeSocket();
  vi.stubGlobal(
    "fetch",
    vi.fn(
      () =>
        new Promise<Response>((resolve) => {
          answerWith = (answer, status = 200) => {
            resolve(Response.json(answer, { status }));
          };
        }),
    ),
  );
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

async function load(answer: unknown, status = 200) {
  await act(async () => {
    answerWith(answer, status);
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
}

function states(): (string | null)[] {
  return [...document.querySelectorAll(".state")].map((cell) => cell.textContent);
}

test("the list shows each run and leads to it", async () => {
  render(<App />);
  act(() => FakeSocket.last.onopen?.());
  await load([run("a", "finished")]);
  const link = screen.getByRole("link", { name: "task a" });
  expect(link.getAttribute("href")).toBe("#/runs/a");
  expect(states()).toEqual(["finished"]);
  expect(screen.queryByRole("status")).toBeNull();
});

test("a change that arrives while the list loads is kept", async () => {
  render(<App />);
  act(() => {
    FakeSocket.last.onopen?.();
    FakeSocket.last.send(run("a", "running"));
    FakeSocket.last.send(run("b"));
  });
  await load([run("a")]);
  expect(states()).toEqual(["opened", "running"]);
  act(() => {
    FakeSocket.last.send(run("a", "failed"));
  });
  expect(states()).toEqual(["opened", "failed"]);
});

test("a lost connection is shown and the list stays", async () => {
  render(<App />);
  act(() => FakeSocket.last.onopen?.());
  await load([run("a")]);
  act(() => {
    FakeSocket.last.end(1006);
  });
  expect(screen.getByRole("status").textContent).toContain("is lost");
  expect(states()).toEqual(["opened"]);
});

function start(task: string): HTMLButtonElement {
  fireEvent.change(screen.getByLabelText("Task"), { target: { value: task } });
  const button = screen.getByRole<HTMLButtonElement>("button", { name: "Start a run" });
  fireEvent.click(button);
  return button;
}

test("a run is started with the task and its view opens", async () => {
  render(<App />);
  expect(start(" ").disabled).toBe(true);
  expect(fetch).not.toHaveBeenCalled();

  expect(start("Read it.").disabled).toBe(true);
  expect(fetch).toHaveBeenCalledExactlyOnceWith(
    "/api/runs",
    expect.objectContaining({ method: "POST", body: '{"task":"Read it."}' }),
  );
  await load(run("new"), 201);
  expect(window.location.hash).toBe("#/runs/new");
});

test("a run that cannot be started is said and the task stays", async () => {
  render(<App />);
  const button = start("Read it.");
  await load({}, 500);
  expect(screen.getByRole("alert").textContent).toContain("could not be started");
  expect(screen.getByLabelText<HTMLTextAreaElement>("Task").value).toBe("Read it.");
  expect(button.disabled).toBe(false);
});
