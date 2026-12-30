import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "../App";
import type { Me, OwnSession, Token } from "../api/me";
import { FakeServer, join, settle } from "../live/fakeServer";
import { UserContext } from "../live/session";

const KIM = { id: "u2", name: "Kim", administrator: false };
const TIME = "2026-01-02T03:04:05Z";
const SECRET = "made-up-value-of-a-token"; // pragma: allowlist secret
const PROOF = { password: "my own long password" };

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
  give({});
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

interface Own {
  me?: Partial<Me>;
  sessions?: OwnSession[];
  tokens?: Token[];
}

function give({ me = {}, sessions = [], tokens = [] }: Own) {
  server.gives.set("/api/me", { ...KIM, text: "", password_set_at: TIME, ...me });
  server.gives.set("/api/me/sessions", { sessions });
  server.gives.set("/api/me/tokens", { tokens });
  server.gives.set("/api/me/sign-ins", { entries: [], older: false, total: 0 });
}

function aSession(id: string, changes: Partial<OwnSession> = {}): OwnSession {
  const at = { began: TIME, last_used: TIME };
  return { id, browser: "Firefox/140.0 (Linux)", own: false, ...at, ...changes };
}

async function open(user: typeof KIM | null = KIM) {
  window.location.hash = "#/profile";
  render(
    <UserContext value={user}>
      <App />
    </UserContext>,
  );
  await join();
}

async function press(name: string) {
  fireEvent.click(screen.getByRole("button", { name }));
  await settle();
}

function write(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

test("the profile shows the name, and the menu of the account leads there", async () => {
  await open();
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Your profile");
  const name = within(screen.getByRole("region", { name: "Name" }));
  expect(name.getByText("Kim")).toBeDefined();
  // The own part of the record is asked for, and never that of all.
  expect(server.asked.some((path) => path.startsWith("/api/me/sign-ins"))).toBe(true);
  expect(server.asked.some((path) => path.startsWith("/api/sign-ins"))).toBe(false);
  fireEvent.click(screen.getByTitle("Account"));
  const link = screen.getByRole("link", { name: "Your profile" });
  expect(link.getAttribute("href")).toBe("#/profile");
});

test("a server that asks nobody to sign in has no profile", async () => {
  await open(null);
  expect(screen.getByText(/^Nobody signs in at this server yet/)).toBeDefined();
  expect(server.asked.some((path) => path.startsWith("/api/me"))).toBe(false);
});

test("a person changes the text for the own agents", async () => {
  await open();
  await press("Change the text for your agents");
  write("Text for your agents", "Answer in short sentences.\n");
  give({ me: { text: "Answer in short sentences." } });
  await press("Keep");
  expect(server.sent).toEqual([
    { method: "PATCH", path: "/api/me", body: { text: "Answer in short sentences." } },
  ]);
  expect(screen.getByText("Answer in short sentences.")).toBeDefined();
});

test("a server without such a text shows no card for it", async () => {
  give({ me: { text: undefined } });
  await open();
  expect(screen.queryByRole("region", { name: "For your agents" })).toBeNull();
  expect(screen.getByRole("region", { name: "Password" })).toBeDefined();
});

test("a new password needs the one of now, which stands first", async () => {
  await open();
  await press("Change the password");
  const form = screen.getByRole("form", { name: "Change the password" });
  const labels = [...form.querySelectorAll("label")].map((label) => label.textContent);
  expect(labels).toEqual(["Your password now", "New password"]);
  write("Your password now", "wrong");
  write("New password", "maple orbit seven");
  server.answers.set("/api/me/password", {
    status: 403,
    body: { detail: "The password is wrong." },
  });
  await press("Set the password");
  expect(screen.getByRole("alert").textContent).toBe("The password is wrong.");
  expect(screen.getByLabelText<HTMLInputElement>("Your password now").value).toBe("");
  expect(screen.getByLabelText<HTMLInputElement>("New password").value).toBe(
    "maple orbit seven",
  );

  server.answers.set("/api/me/password", { status: 200, body: {} });
  write("Your password now", PROOF.password);
  await press("Set the password");
  expect(server.sent.at(-1)).toEqual({
    method: "PUT",
    path: "/api/me/password",
    body: { proof: PROOF, new_password: "maple orbit seven" },
  });
  expect(screen.getByText(/^The password was changed/)).toBeDefined();
  expect(document.documentElement.outerHTML).not.toContain("maple orbit seven");
});

test("a person ends other sessions and not the one of the page", async () => {
  const own = aSession("s1", { browser: "(Windows NT 10.0) Edg/140.0", own: true });
  give({ sessions: [own, aSession("s2"), aSession("s3", { browser: null })] });
  await open();
  const rows = within(screen.getByRole("list", { name: "Your sessions" }));
  expect(rows.getAllByRole("button")).toHaveLength(2);
  expect(rows.getByText("Edge on Windows, this page")).toBeDefined();
  await press("End the session of An unknown browser");
  give({ sessions: [own] });
  await press("End all others");
  expect(server.sent.map(({ method, path }) => [method, path])).toEqual([
    ["DELETE", "/api/me/sessions/s3"],
    ["DELETE", "/api/me/sessions"],
  ]);
  expect(screen.queryByRole("button", { name: "End all others" })).toBeNull();
});

test("a token is shown once and stays nowhere", async () => {
  await open();
  expect(screen.getByText("None yet.")).toBeDefined();
  await press("New token");
  write("What it is for", " editor ");
  write("Ends", "30");
  write("Your own password", PROOF.password);
  const token = { id: "t1", name: "editor", ends: TIME, last_used: null };
  server.answers.set("/api/me/tokens", { status: 201, body: { token, value: SECRET } });
  give({ tokens: [token] });
  await press("Make the token");
  expect(server.sent).toEqual([
    { method: "POST", path: "/api/me/tokens", body: { name: "editor", days: 30, proof: PROOF } },
  ]);
  expect(screen.getByText(SECRET)).toBeDefined();
  expect(screen.getByText(/, not used yet$/)).toBeDefined();

  await press("I have it");
  await press("New token");
  const left = [
    document.documentElement.outerHTML,
    window.location.href,
    JSON.stringify([localStorage, sessionStorage].map((kept) => Object.entries(kept))),
    JSON.stringify([...server.gives.values()]),
  ];
  expect(left.join()).not.toContain(SECRET);
});

test("a token that ended says so", async () => {
  const later = new Date(Date.now() + 86_400_000).toISOString();
  give({
    tokens: [
      { id: "t2", name: "new", ends: later, last_used: null },
      { id: "t1", name: "old", ends: TIME, last_used: null },
    ],
  });
  await open();
  const rows = within(screen.getByRole("list", { name: "Your tokens" }));
  const said = rows.getAllByRole("listitem").map((row) => row.textContent.slice(0, 9));
  expect(said).toEqual(["newEnds ", "oldEnded "].map((one) => expect.stringContaining(one) as string));
});

test("a token is removed after a question", async () => {
  give({ tokens: [{ id: "t1", name: "editor", ends: TIME, last_used: TIME }] });
  await open();
  await press("Remove the token editor");
  expect(server.sent).toEqual([]);
  give({});
  await press("Remove the token");
  expect(server.sent.map(({ method, path }) => [method, path])).toEqual([
    ["DELETE", "/api/me/tokens/t1"],
  ]);
  expect(screen.getByText("None yet.")).toBeDefined();
});
