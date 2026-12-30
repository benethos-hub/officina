import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Settings } from "../api/ahead";
import { App } from "../App";
import { FakeServer, join, settle } from "../live/fakeServer";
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

function give(changes: Partial<Settings> = {}) {
  server.gives.set(PATH, { writing_rules: RULES, answer_language: "German", ...changes });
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
  fireEvent.click(screen.getByRole("button", { name: /Account/ }));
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
  expect(rules.getByText("52 of 4,000 characters.")).toBeTruthy();
  fireEvent.change(field, { target: { value: "  Write plainly.\n" } });
  give({ writing_rules: "Write plainly." });
  await press(rules, "Keep");
  expect(server.sent).toEqual([
    {
      method: "PUT",
      path: PATH,
      body: { writing_rules: "Write plainly.", answer_language: "German" },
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
  expect(server.sent[0]?.body).toEqual({ writing_rules: RULES, answer_language: "" });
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
