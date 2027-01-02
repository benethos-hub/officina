import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "../App";
import type { User } from "../api/session";
import type { Account, SignInEntry } from "../api/users";
import { FakeServer, join, settle } from "../live/fakeServer";
import { UserContext, page } from "../live/session";
import { sayWhat } from "./SignIns";

const ROBIN = { id: "u1", name: "Robin", role: "administrator" } as const;
const TIME = "2026-01-02T03:04:05Z";
const SECRET = "maple orbit seven lantern";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
  give([anAccount("u1", "Robin", { role: "administrator" }), anAccount("u2", "Kim")]);
  server.gives.set("/api/sign-ins", aRecord([]));
  server.gives.set("/api/sign-ins?user=u1", aRecord([]));
  server.gives.set("/api/sign-ins?user=u2", aRecord([]));
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

function anAccount(id: string, name: string, changes: Partial<Account> = {}): Account {
  return {
    id,
    name,
    role: "user",
    state: "active",
    one_time_until: null,
    password_set_at: TIME,
    last_sign_in: TIME,
    sessions: 0,
    tokens: [],
    second_factors: [],
    projects: 0,
    ...changes,
  };
}

function anEntry(number: number, changes: Partial<SignInEntry> = {}): SignInEntry {
  return {
    number,
    time: TIME,
    kind: "signed_in",
    user: { id: "u2", name: "Kim" },
    address: "192.0.2.17",
    by: null,
    about: null,
    ...changes,
  };
}

function aRecord(entries: SignInEntry[]) {
  return { entries, older: false, total: entries.length };
}

function give(users: Account[]) {
  server.gives.set("/api/users", { users });
}

async function open(address: string, user: User = ROBIN) {
  window.location.hash = address;
  render(
    <UserContext value={user}>
      <App />
    </UserContext>,
  );
  await join();
}

async function press(name: string | RegExp) {
  fireEvent.click(screen.getByRole("button", { name }));
  await settle();
}

async function prove(button: string) {
  fireEvent.change(screen.getByLabelText("Your own password"), {
    target: { value: "my own long password" },
  });
  await press(button);
}

const PROOF = { password: "my own long password" };

function card(title: string) {
  return within(screen.getByRole("region", { name: title }));
}

test("the list names each user, how they stand and who one is", async () => {
  give([
    anAccount("u1", "Robin", { role: "administrator" }),
    anAccount("u2", "Kim", { state: "switched_off" }),
    anAccount("u3", "Sam", { state: "password_due", last_sign_in: null }),
  ]);
  await open("#/users");
  const rows = within(screen.getByRole("list", { name: "Users" })).getAllByRole("link");
  expect(rows.map((row) => row.getAttribute("href"))).toEqual([
    "#/users/u1",
    "#/users/u2",
    "#/users/u3",
  ]);
  expect(rows[0]?.textContent).toMatch(/^Robin, youAdministratoractive/);
  expect(rows[1]?.textContent).toMatch(/^Kimswitched off/);
  expect(rows[2]?.textContent).toBe("Saminvitednever signed in");
});

test("the page says which projects a user sees", async () => {
  await open("#/users");
  expect(
    screen.getByText(
      "Every user sees the own projects and those shared with that user." +
        " That holds for an administrator too, who also manages the users.",
    ),
  ).toBeDefined();
});

test("a long list of users comes in parts", async () => {
  give(Array.from({ length: 25 }, (_, at) => anAccount(`u${String(at)}`, `n${String(at)}`)));
  await open("#/users");
  const list = () => within(screen.getByRole("list", { name: "Users" })).getAllByRole("link");
  expect(list()).toHaveLength(20);
  await press("Show more");
  expect(list()).toHaveLength(25);
});

test("a new user gets a one-time password that is shown once and stays nowhere", async () => {
  await open("#/users");
  await press("New user");
  fireEvent.change(screen.getByLabelText("Name"), { target: { value: " Sam " } });
  fireEvent.click(screen.getByLabelText("An administrator"));
  server.answers.set("/api/users", {
    status: 201,
    body: { user: anAccount("u3", "Sam"), password: SECRET, until: TIME },
  });
  give([anAccount("u1", "Robin"), anAccount("u3", "Sam", { state: "password_due" })]);
  await prove("Make the user");
  expect(server.sent).toEqual([
    {
      method: "POST",
      path: "/api/users",
      body: { name: "Sam", role: "administrator", proof: PROOF },
    },
  ]);
  expect(card("Sam can sign in now").getByText(SECRET)).toBeDefined();
  expect(screen.getByRole("link", { name: /^Sam/ })).toBeDefined();

  await press("I have it");
  const left = () => [
    document.documentElement.outerHTML,
    window.location.href,
    JSON.stringify([localStorage, sessionStorage].map((kept) => Object.entries(kept))),
    JSON.stringify([...server.gives.values()]),
  ];
  expect(left().join()).not.toContain(SECRET);
  // Nothing brings it back, also not the same form.
  await press("New user");
  expect(left().join()).not.toContain(SECRET);
  expect(screen.getByLabelText<HTMLInputElement>("Name").value).toBe("");
  expect(screen.getByLabelText<HTMLInputElement>("Your own password").value).toBe("");
});

test("a wrong password is asked for again, and a name that is taken keeps it", async () => {
  await open("#/users");
  await press("New user");
  fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Kim" } });
  server.answers.set("/api/users", { status: 409, body: { detail: "The name is taken." } });
  await prove("Make the user");
  expect(screen.getByRole("alert").textContent).toBe("The name is taken.");
  const field = screen.getByLabelText<HTMLInputElement>("Your own password");
  expect(field.value).toBe(PROOF.password);

  server.answers.set("/api/users", {
    status: 429,
    body: { detail: "Too many wrong tries." },
    headers: { "Retry-After": "60" },
  });
  await press("Make the user");
  expect(field.value).toBe("");
  expect(screen.getByText("The next try counts in 60 seconds.")).toBeDefined();
  const button = screen.getByRole<HTMLButtonElement>("button", { name: "Make the user" });
  expect(button.disabled).toBe(true);
});

test("the page of a user gives them a new one-time password", async () => {
  await open("#/users/u2");
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Kim");
  await press("Give a new one-time password");
  server.answers.set("/api/users/u2/password", {
    status: 200,
    body: { password: SECRET, until: TIME },
  });
  give([anAccount("u2", "Kim", { state: "password_due", one_time_until: TIME })]);
  await prove("Make the password");
  expect(server.sent.at(-1)?.body).toEqual({ proof: PROOF });
  const access = card("Access");
  expect(access.getByText(SECRET)).toBeDefined();
  expect(access.getByText(/a one-time password, until/)).toBeDefined();
  await press("I have it");
  expect(document.documentElement.outerHTML).not.toContain(SECRET);
});

test("the role of another user changes with the own password", async () => {
  await open("#/users/u2");
  expect(card("Administrator").getByText(/^No\./).textContent).toBe(
    "No. This user works in their own projects and in those shared with them for" +
      " writing, and does not manage users.",
  );
  await press("Change whether this is an administrator");
  give([anAccount("u2", "Kim", { role: "administrator" })]);
  await prove("Make them an administrator");
  expect(server.sent).toEqual([
    { method: "PATCH", path: "/api/users/u2", body: { role: "administrator", proof: PROOF } },
  ]);
  expect(card("Administrator").getByText(/^Yes\./)).toBeDefined();
  expect(screen.queryByLabelText("Your own password")).toBeNull();
  await press("Change whether this is an administrator");
  await prove("Remove them as an administrator");
  expect(server.sent[1]).toEqual({
    method: "PATCH",
    path: "/api/users/u2",
    body: { role: "user", proof: PROOF },
  });
});

test("what a user has open is ended, and the second factor needs the password", async () => {
  give([
    anAccount("u2", "Kim", { sessions: 2, tokens: ["editor"], second_factors: ["Phone"] }),
  ]);
  await open("#/users/u2");
  await press("End all sessions");
  expect(server.sent).toEqual([]);
  await press("End the sessions");
  await press("Remove all tokens");
  await press("Remove the tokens");
  await press("Take the second factor away");
  expect(card("Access").getByText(/^The password stays as it is\./)).toBeDefined();
  await prove("Take it away");
  expect(server.sent).toEqual([
    { method: "DELETE", path: "/api/users/u2/sessions", body: undefined },
    { method: "DELETE", path: "/api/users/u2/tokens", body: undefined },
    { method: "DELETE", path: "/api/users/u2/second-factor", body: { proof: PROOF } },
  ]);
});

test("a user is switched off after a question, and on again with the own password", async () => {
  await open("#/users/u2");
  await press("Switch off");
  expect(screen.getByText(/^Switch Kim off\?/).textContent).toContain(
    "The chats that they shared go out of sight until they are switched on again.",
  );
  expect(server.sent).toEqual([]);
  give([anAccount("u2", "Kim", { state: "switched_off" })]);
  await press("Switch Kim off");
  // Nobody who is switched off gets a password.
  expect(screen.queryByRole("button", { name: "Give a new one-time password" })).toBeNull();
  await press("Switch on again");
  expect(server.sent).toHaveLength(1);
  give([anAccount("u2", "Kim")]);
  await prove("Switch Kim on");
  expect(server.sent.map(({ body }) => body)).toEqual([
    { switched_off: true },
    { switched_off: false, proof: PROOF },
  ]);
  expect(screen.getByRole("button", { name: "Switch off" })).toBeDefined();
});

test("a user is removed with the own password, and the page leads back to the list", async () => {
  await open("#/users/u2");
  await press("Remove");
  expect(screen.getByText(/^Remove Kim for good\?/).textContent).toContain(
    "Their chats go out of sight, the shared ones too.",
  );
  server.answers.set("/api/users/u2", {
    status: 403,
    body: { detail: "The password is wrong." },
  });
  await prove("Remove Kim");
  expect(screen.getByRole("alert").textContent).toBe("The password is wrong.");
  expect(window.location.hash).toBe("#/users/u2");
  server.answers.delete("/api/users/u2");
  await prove("Remove Kim");
  expect(server.sent.at(-1)).toEqual({
    method: "DELETE",
    path: "/api/users/u2",
    body: { proof: PROOF },
  });
  expect(window.location.hash).toBe("#/users");
});

test("a person who leaves before a user is removed stays where they went", async () => {
  await open("#/users/u2");
  await press("Remove");
  const during = () => {
    window.location.hash = "#/working";
  };
  server.answers.set("/api/users/u2", { status: 204, during });
  await prove("Remove Kim");
  expect(server.sent).toHaveLength(1);
  expect(window.location.hash).toBe("#/working");
});

test("the projects of a user who is removed go to somebody who is picked", async () => {
  give([anAccount("u1", "Robin"), anAccount("u2", "Kim", { projects: 2 })]);
  const active = [
    { id: "u1", name: "Robin" },
    { id: "u2", name: "Kim" },
    { id: "u3", name: "Sam" },
  ];
  server.gives.set("/api/users/active", { users: active });
  await open("#/users/u2");
  await press("Remove");
  expect(screen.getByText(/^Kim owns 2 projects, those in the archive included\./)).toBeDefined();
  const field = screen.getByLabelText<HTMLSelectElement>("Who gets the projects");
  // The removed user is no choice.
  expect([...field.options].map(({ text }) => text)).toEqual(["Pick a user", "Robin", "Sam"]);
  // Nobody is picked for the person, and nothing is sent before they do it.
  await prove("Remove Kim");
  expect(server.sent).toEqual([]);
  fireEvent.change(field, { target: { value: "u3" } });
  await prove("Remove Kim");
  expect(server.sent).toEqual([
    { method: "DELETE", path: "/api/users/u2", body: { proof: PROOF, next_owner: "u3" } },
  ]);
  expect(window.location.hash).toBe("#/users");
});

test("a user who got a project meanwhile is not removed before somebody is picked", async () => {
  await open("#/users/u2");
  await press("Remove");
  expect(screen.queryByLabelText("Who gets the projects")).toBeNull();
  const detail = "This user owns one project. Name who gets what they own.";
  server.answers.set("/api/users/u2", { status: 409, body: { detail } });
  give([anAccount("u2", "Kim", { projects: 1 })]);
  server.gives.set("/api/users/active", { users: [{ id: "u2", name: "Kim" }] });
  await prove("Remove Kim");
  expect(screen.getByRole("alert").textContent).toBe(detail);
  expect(screen.getByText(/^Kim owns one project, those/)).toBeDefined();
  const field = screen.getByLabelText<HTMLSelectElement>("Who gets the projects");
  expect([...field.options].map(({ text }) => text)).toEqual(["There is no other user"]);
});

test("nobody ends, unmarks or resets the own user, but the own name can change", async () => {
  const anew = vi.spyOn(page, "beginAnew").mockImplementation(() => undefined);
  give([anAccount("u1", "Robin", { role: "administrator", sessions: 1, tokens: ["editor"] })]);
  await open("#/users/u1");
  const sheet = screen.getByRole("main");
  expect(
    within(sheet)
      .getAllByRole("button")
      .map((button) => button.getAttribute("aria-label") ?? button.textContent),
  ).toEqual(["Change the name"]);
  await press("Change the name");
  fireEvent.change(screen.getByRole("textbox", { name: "Name" }), {
    target: { value: "Robin B " },
  });
  await prove("Keep");
  expect(server.sent.at(-1)?.body).toEqual({ name: "Robin B", proof: PROOF });
  expect(anew).toHaveBeenCalledOnce();
});

test("an address of a user who is gone says so", async () => {
  await open("#/users/u9");
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("No such user");
});

test("a long record comes in parts, and each request says how long its part is", async () => {
  const all = Array.from({ length: 45 }, (_, at) => anEntry(45 - at));
  server.gives.set("/api/sign-ins", { entries: all, older: false, total: all.length });
  await open("#/sign-ins");
  const rows = () =>
    within(screen.getByRole("list", { name: "Record of the sign-ins" })).getAllByRole(
      "listitem",
    );
  expect(rows()).toHaveLength(20);
  // The server gives 50 of these when nobody names a number.
  expect(server.asked.filter((path) => path.startsWith("/api/sign-ins"))).toEqual([
    "/api/sign-ins?most=20",
  ]);
  await press("Show more");
  expect(rows()).toHaveLength(40);
  await press("Show more");
  expect(rows()).toHaveLength(45);
  expect(screen.queryByRole("button", { name: "Show more" })).toBeNull();
});

test("the record says what happened, to whom and from where", async () => {
  server.gives.set(
    "/api/sign-ins",
    aRecord([
      anEntry(3),
      anEntry(2, { kind: "refused", user: null }),
      anEntry(1, { kind: "user_made", by: { id: "u1", name: "Robin" } }),
      anEntry(0, {
        kind: "switched_off",
        user: { id: "u7", name: null },
        by: { id: "u8", name: null },
        address: "the machine of the server",
      }),
    ]),
  );
  await open("#/sign-ins");
  const rows = within(screen.getByRole("list", { name: "Record of the sign-ins" }))
    .getAllByRole("listitem")
    .map((row) => row.querySelector(".what")?.textContent);
  expect(rows).toEqual([
    "Kim signed infrom 192.0.2.17",
    "A name that nobody has was refusedfrom 192.0.2.17",
    "Kim was made by Robinfrom 192.0.2.17",
    "A removed user was switched off by a removed userfrom the machine of the server",
  ]);
  // The page of a removed user is gone, so nothing leads there.
  expect(document.querySelector('a[href$="u7"]')).toBeNull();
});

test("a long record comes in parts, and the one of a user leaves the name out", async () => {
  const entries = Array.from({ length: 30 }, (_, at) => anEntry(30 - at));
  server.gives.set("/api/sign-ins?user=u2", aRecord(entries));
  await open("#/users/u2");
  const rows = () =>
    within(screen.getByRole("list", { name: "Record of the sign-ins" })).getAllByRole(
      "listitem",
    );
  expect(rows()).toHaveLength(20);
  expect(rows()[0]?.textContent).toMatch(/^Signed in/);
  await press("Show more");
  expect(rows()).toHaveLength(30);
});

test("each kind of entry has words, and an unknown one stands there as it is", () => {
  expect(sayWhat(anEntry(1, { kind: "token_made", about: "editor" }))).toBe(
    "made the token editor",
  );
  const by = { id: "u1", name: "Robin" };
  const said = (kind: SignInEntry["kind"]) => sayWhat(anEntry(1, { kind, by }));
  expect(said("one_time_password_given")).toBe("was given a one-time password by Robin");
  expect(said("removed_as_administrator")).toBe(
    "was removed as an administrator by Robin",
  );
  expect(said("sessions_ended")).toBe("was signed out everywhere by Robin");
  expect(sayWhat({ ...anEntry(1), kind: "passkey_renamed" as "renamed" })).toBe("passkey renamed");
});

test.each(["#/users", "#/users/u2", "#/sign-ins"])(
  "a user who is no administrator asks for nothing at %s",
  async (address) => {
    await open(address, { id: "u2", name: "Kim", role: "user" });
    expect(screen.getByText("Only an administrator manages the users.")).toBeDefined();
    expect(server.asked.filter((path) => /users|sign-ins/.test(path))).toEqual([]);
    fireEvent.click(screen.getByTitle("Account"));
    expect(screen.queryByRole("link", { name: "Users" })).toBeNull();
  },
);

test("the menu of the account leads an administrator to the users", async () => {
  await open("#/overview");
  fireEvent.click(screen.getByTitle("Account"));
  expect(screen.getByRole("link", { name: "Users" }).getAttribute("href")).toBe("#/users");
});
