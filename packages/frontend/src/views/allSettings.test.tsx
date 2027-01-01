import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { KeptSettings, ProjectDefaults, SettingsForAll } from "../api/types";
import { App } from "../App";
import { FakeServer, join, settle } from "../live/fakeServer";
import { UserContext } from "../live/session";
import { ALL_SETTINGS, pageOf } from "./address";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

const PATH = "/api/settings";
const RULES = "Write short sentences.\nSay it when you are not sure.";

const VALUES: ProjectDefaults = {
  results: "auto",
  questions: "manual",
  memory: "auto",
  pinned_size: 4000,
  thread_points_size: 2000,
  directory_size: 2500,
  archive_size: 10_000_000,
  skills: ["word-document", "review"],
  coordinator_model: null,
  notices: true,
  threads_at_work: 3,
  lasting_branches: false,
};

function give(changes: Partial<SettingsForAll> = {}) {
  const all: KeptSettings = {
    writing_rules: RULES,
    answer_language: "German",
    new_project: VALUES,
    // The page never sends these two back. The server would refuse them.
    by_user: { id: "u1", name: "Ada" },
    changed_at: "2026-01-02T03:04:05Z",
    ...changes,
  };
  server.gives.set(PATH, all);
}

async function open() {
  window.location.hash = ALL_SETTINGS;
  render(<App />);
  await join();
}

function page() {
  return within(screen.getByRole("main"));
}

function card(title: string) {
  const heading = page().getByRole("heading", { name: title });
  return within(heading.closest<HTMLElement>(".card") ?? heading);
}

async function press(within_: ReturnType<typeof card>, name: string) {
  fireEvent.click(within_.getByRole("button", { name }));
  await settle();
}

/** A search by text that keeps the spaces of the page. French groups digits with its own. */
const AS_WRITTEN = { normalizer: (text: string) => text };

test("the settings for all projects have an address of their own", () => {
  expect(pageOf(ALL_SETTINGS)).toEqual({ name: "all-settings" });
  // The settings of one project stand below the project.
  expect(pageOf("#/projects/parking/settings")).toEqual({ name: "settings", id: "parking" });
  expect(pageOf("#/settings/other")).toEqual({ name: "unknown" });
});

test("the page shows the two texts and says whom each one reaches", async () => {
  give();
  await open();
  expect(document.title).toBe("Settings for all projects - Officina");
  expect(card("Writing rules").getByText(/Write short sentences/).className).toBe("written");
  expect(card("Writing rules").getByText(/Where the two differ, the project counts/)).toBeTruthy();
  expect(card("Language of the answers").getByText("German")).toBeTruthy();
  expect(card("Language of the answers").getByText(/Code and commits do not follow/)).toBeTruthy();
});

test("the menu of the account leads to the page and marks it when it is open", async () => {
  give();
  await open();
  fireEvent.click(screen.getByTitle("Account"));
  const entry = screen.getByRole("link", { name: "Settings for all projects" });
  expect(entry.getAttribute("href")).toBe(ALL_SETTINGS);
  expect(entry.getAttribute("aria-current")).toBe("true");
});

test("the writing rules are changed, and the other text goes along as it is", async () => {
  give();
  await open();
  const rules = card("Writing rules");
  await press(rules, "Edit");
  const field = rules.getByRole<HTMLTextAreaElement>("textbox", { name: "Writing rules" });
  expect([field.value, field.maxLength]).toEqual([RULES, 4000]);
  // A number stands in the form of the browser, as everywhere on the pages.
  const most = (4_000).toLocaleString();
  expect(rules.getByText(`52 of ${most} characters.`, AS_WRITTEN)).toBeTruthy();
  fireEvent.change(field, { target: { value: "  Write plainly.\n" } });
  give({ writing_rules: "Write plainly." });
  await press(rules, "Keep");
  expect(server.sent).toEqual([
    {
      method: "PUT",
      path: PATH,
      // The server sets everything at once. So the page sends all of it.
      body: { writing_rules: "Write plainly.", answer_language: "German", new_project: VALUES },
    },
  ]);
  // The server tells no change of the settings. The page asks for them again.
  expect(server.asked.filter((path) => path === PATH)).toHaveLength(2);
  expect(rules.getByText("Write plainly.").className).toBe("written");
  expect(rules.queryByRole("textbox")).toBeNull();
});

test("the language of the answers is changed or taken away", async () => {
  give();
  await open();
  const language = card("Language of the answers");
  await press(language, "Change");
  const field = language.getByRole<HTMLInputElement>("textbox", { name: "Language" });
  expect([field.value, field.maxLength]).toEqual(["German", 60]);
  fireEvent.change(field, { target: { value: " " } });
  give({ answer_language: "" });
  await press(language, "Keep");
  expect(server.sent[0]?.body).toEqual({
    writing_rules: RULES,
    answer_language: "",
    new_project: VALUES,
  });
  expect(language.getByText("None is set. An agent chooses it by itself.")).toBeTruthy();
});

test("a draft is dropped, and a refusal of the server stands in the form", async () => {
  give({ writing_rules: "" });
  await open();
  const rules = card("Writing rules");
  expect(rules.getByText("None yet.")).toBeTruthy();
  await press(rules, "Edit");
  await press(rules, "Cancel");
  expect(server.sent).toEqual([]);
  await press(rules, "Edit");
  server.answers.set(PATH, { status: 409, body: { detail: "Another person changed them." } });
  await press(rules, "Keep");
  expect(rules.getByRole("alert").textContent).toBe("Another person changed them.");
  expect(rules.getByRole("textbox", { name: "Writing rules" })).toBeTruthy();
});

test("a server of an earlier version has no such settings, and the page says so", async () => {
  await open();
  expect(page().getByRole("alert").textContent).toBe(
    "The server knows no settings for all projects. It can be older than this page.",
  );
  expect(page().queryByRole("heading", { name: "Writing rules" })).toBeNull();
});

test("the page shows what a new project begins with", async () => {
  give({ new_project: VALUES });
  await open();
  const values = card("Coordinator, threads and memory");
  const facts = [...(values.getByText("Results").closest("dl")?.querySelectorAll("dd") ?? [])];
  expect(facts.map((fact) => fact.textContent)).toEqual([
    "confirmed by the coordinator, a person when it is unsure",
    "answered by a person",
    "taken into the memory by the coordinator, a person when it is unsure",
    "with the model of its type",
    "the coordinator hears of each thread",
    "up to 3 threads",
    "each run gets one of its own",
    `${(4_000).toLocaleString()} characters of pinned entries, ${(2_500).toLocaleString()} of the directory of the others, ${(2_000).toLocaleString()} of the points of a thread, an archive of 10 MB`,
    "word-document, review",
  ]);
  expect(values.getByText(/A project that exists keeps its own/)).toBeTruthy();
});

test("the values of a new project are changed, and the texts go along as they are", async () => {
  give({ new_project: VALUES });
  await open();
  const values = card("Coordinator, threads and memory");
  await press(values, "Change");
  fireEvent.change(values.getByRole("combobox", { name: "Who confirms the result of a thread" }), {
    target: { value: "manual" },
  });
  fireEvent.change(values.getByRole("textbox", { name: "Model of the coordinator" }), {
    target: { value: " sonnet " },
  });
  fireEvent.click(values.getByRole("checkbox", { name: /The coordinator hears/ }));
  fireEvent.change(values.getByRole("spinbutton", { name: "Threads that work side by side" }), {
    target: { value: "5" },
  });
  fireEvent.click(values.getByRole("checkbox", { name: /lasting name/ }));
  fireEvent.change(values.getByRole("spinbutton", { name: /^Characters of the directory/ }), {
    target: { value: "1200" },
  });
  fireEvent.change(values.getByRole("spinbutton", { name: /Megabytes of the archive/ }), {
    target: { value: "2.5" },
  });
  const changed: ProjectDefaults = {
    ...VALUES,
    results: "manual",
    coordinator_model: "sonnet",
    notices: false,
    threads_at_work: 5,
    lasting_branches: true,
    directory_size: 1_200,
    archive_size: 2_500_000,
  };
  give({ new_project: changed });
  await press(values, "Keep the values");
  expect(server.sent).toEqual([
    {
      method: "PUT",
      path: PATH,
      body: { writing_rules: RULES, answer_language: "German", new_project: changed },
    },
  ]);
  expect(values.getByText("up to 5 threads")).toBeTruthy();
  expect(values.queryByRole("form")).toBeNull();
});

test("values that the server refuses stay in their form", async () => {
  give({ new_project: VALUES });
  server.answers.set(PATH, { status: 422, body: { detail: "No worker has this model." } });
  await open();
  const values = card("Coordinator, threads and memory");
  await press(values, "Change");
  await press(values, "Keep the values");
  expect(values.getByRole("alert").textContent).toBe("No worker has this model.");
  await press(values, "Cancel");
  expect(values.getByText("up to 3 threads")).toBeTruthy();
});

test("a user who is no administrator reads the settings and changes none", async () => {
  give();
  window.location.hash = ALL_SETTINGS;
  render(
    <UserContext value={{ id: "u2", name: "Kim", administrator: false }}>
      <App />
    </UserContext>,
  );
  await join();
  expect(page().getByText(/An administrator changes them\./).textContent).toContain(
    "Changed last by Ada, ",
  );
  expect(card("Writing rules").queryByRole("button")).toBeNull();
  expect(card("Language of the answers").getByText("German")).toBeTruthy();
  expect(card("Language of the answers").queryByRole("button")).toBeNull();
  expect(card("Coordinator, threads and memory").queryByRole("button")).toBeNull();
});

test("an administrator changes them and reads who did so last", async () => {
  give();
  window.location.hash = ALL_SETTINGS;
  render(
    <UserContext value={{ id: "u1", name: "Ada", administrator: true }}>
      <App />
    </UserContext>,
  );
  await join();
  expect(page().getByText(/^\s*Changed last by you, /)).toBeTruthy();
  expect(page().queryByText(/An administrator changes them/)).toBeNull();
  expect(card("Writing rules").getByRole("button", { name: "Edit" })).toBeTruthy();
});
