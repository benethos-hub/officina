import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "../App";
import type { Factor, SecondFactor } from "../api/secondFactor";
import { FakeServer, join, settle } from "../live/fakeServer";
import { UserContext } from "../live/session";
import { Entrance } from "./Entrance";

const KIM = { id: "u2", name: "Kim", administrator: false };
const TIME = "2026-01-02T03:04:05Z";
const SESSION = "/api/session";
const SECOND = `${SESSION}/second-factor`;
const OWN = "/api/me/second-factor";
const PASSWORD = "my own long password";
const CODES = ["made-up-1", "made-up-2"];
const BASE = { state: "nobody", user: null, users_exist: true, required: true, ways: [] };
const IN = { ...BASE, state: "signed_in", user: KIM };

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

/** A browser with a device that answers. */
function giveDevice(device: () => Promise<unknown>) {
  const parse = (options: unknown) => options;
  vi.stubGlobal("isSecureContext", true);
  vi.stubGlobal("PublicKeyCredential", {
    parseRequestOptionsFromJSON: parse,
    parseCreationOptionsFromJSON: parse,
  });
  Object.defineProperty(navigator, "credentials", {
    configurable: true,
    value: { get: device, create: device },
  });
}

const answers = () => Promise.resolve({ toJSON: () => ({ id: "from the device" }) });

async function press(name: string) {
  fireEvent.click(screen.getByRole("button", { name }));
  await settle();
}

function write(label: string, value: string) {
  // A card can have the name of a field.
  const [field] = screen.getAllByLabelText(label).filter((one) => one.matches("input"));
  if (field === undefined) throw new Error(`no field ${label}`);
  fireEvent.change(field, { target: { value } });
}

const sent = () => server.sent.map(({ method, path, body }) => [method, path, body]);

/** Come to the second step: the password was right. */
async function openStep(ways: string[]) {
  server.gives.set(SESSION, { ...BASE, state: "second_factor_due", ways });
  render(
    <Entrance>
      <p>inside</p>
    </Entrance>,
  );
  await settle();
}

test("a code from the app is the second step", async () => {
  await openStep(["code", "recovery_code"]);
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("One more step");
  server.answers.set(SECOND, { status: 403, body: { detail: "The code is wrong." } });
  write("Code from your app", "123 456");
  await press("Sign in");
  expect(sent()).toEqual([["POST", SECOND, { code: "123456" }]]);
  expect(screen.getByRole("alert").textContent).toBe("The code is wrong.");
  expect(screen.getByLabelText<HTMLInputElement>("Code from your app").value).toBe("");

  server.answers.set(SECOND, { status: 200, body: IN });
  write("Code from your app", "654321");
  await press("Sign in");
  expect(screen.getByText("inside")).toBeDefined();
});

test("a recovery code takes the place of a device that is not there", async () => {
  await openStep(["code", "recovery_code"]);
  await press("Use a recovery code");
  expect(document.activeElement).toBe(screen.getByLabelText("Recovery code"));
  write("Recovery code", " made-up-1 ");
  server.answers.set(SECOND, { status: 200, body: IN });
  await press("Sign in");
  expect(sent()).toEqual([["POST", SECOND, { recovery_code: "made-up-1" }]]);
});

test("a passkey answers to what the server asks", async () => {
  giveDevice(answers);
  await openStep(["passkey", "code"]);
  // There is no field to write in, so the button has the focus.
  expect(document.activeElement?.textContent).toBe("Ask the device");
  server.answers.set(`${SECOND}/passkey`, { status: 200, body: { challenge: "c" } });
  server.answers.set(SECOND, { status: 200, body: IN });
  await press("Ask the device");
  expect(sent()).toEqual([
    ["POST", `${SECOND}/passkey`, undefined],
    ["POST", SECOND, { passkey: { id: "from the device" } }],
  ]);
  expect(screen.getByText("inside")).toBeDefined();
});

test("a device that refuses leaves the other ways open", async () => {
  giveDevice(() => Promise.reject(new DOMException("no", "NotAllowedError")));
  await openStep(["passkey", "code"]);
  server.answers.set(`${SECOND}/passkey`, { status: 200, body: { challenge: "c" } });
  await press("Ask the device");
  expect(screen.getByRole("alert").textContent).toMatch(/^The device did not do it\./);
  await press("Use a code from an app");
  expect(screen.getByLabelText("Code from your app")).toBeDefined();
});

test("a browser without passkeys does not offer one", async () => {
  await openStep(["passkey", "code"]);
  expect(screen.getByLabelText("Code from your app")).toBeDefined();
  expect(screen.queryByRole("button", { name: "Use a passkey" })).toBeNull();
  cleanup();
  await openStep(["passkey"]);
  expect(screen.getByText(/^Your second factor is a passkey, and this browser/)).toBeDefined();
});

test("a sign-in that waited too long begins with the password again", async () => {
  await openStep(["code"]);
  server.answers.set(SECOND, { status: 401, body: { detail: "Over." } });
  write("Code from your app", "123456");
  await press("Sign in");
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Sign in");
  expect(screen.getByText(/^The sign-in took too long/)).toBeDefined();
});

test("a person can begin again, and the sign-in that waits ends", async () => {
  await openStep(["code"]);
  await press("Begin again");
  expect(sent()).toEqual([["DELETE", SESSION, undefined]]);
  expect(screen.getByLabelText("Name")).toBeDefined();
  expect(screen.queryByText(/^The sign-in took too long/)).toBeNull();
});

function aFactor(id: string, name: string): Factor {
  return { id, name, added: TIME, last_used: null };
}

function give(changes: Partial<SecondFactor> = {}) {
  server.gives.set(OWN, {
    devices: [],
    apps: [],
    recovery_codes_left: 0,
    possible: true,
    ...changes,
  });
}

async function openProfile() {
  server.gives.set("/api/me", { ...KIM, text: "", password_set_at: TIME });
  window.location.hash = "#/profile";
  render(
    <UserContext value={KIM}>
      <App />
    </UserContext>,
  );
  await join();
}

const card = () => within(screen.getByRole("region", { name: "Second factor" }));

/** Nothing of a secret stays once a person put it away. */
function expectGone(secrets: string[]) {
  const left = [
    document.documentElement.outerHTML,
    window.location.href,
    JSON.stringify([localStorage, sessionStorage].map((kept) => Object.entries(kept))),
  ].join();
  for (const secret of secrets) expect(left).not.toContain(secret);
}

test("a server without second factors shows no card for them", async () => {
  await openProfile();
  expect(screen.getByRole("region", { name: "Password" })).toBeDefined();
  expect(screen.queryByRole("region", { name: "Second factor" })).toBeNull();
});

test("a server without a key says why nothing can be added", async () => {
  give({ possible: false });
  await openProfile();
  expect(card().getByText(/^This server has no key for credentials/)).toBeDefined();
  expect(card().queryByRole("button")).toBeNull();
});

test("a server that takes no passkeys is offered none", async () => {
  giveDevice(answers);
  give({ devices: undefined, apps: [aFactor("a1", "phone")], recovery_codes_left: 9 });
  await openProfile();
  const own = card();
  expect(own.queryByRole("button", { name: "Add a passkey" })).toBeNull();
  expect(own.queryByText(/passkey/i)).toBeNull();
  expect(own.getByRole("button", { name: "Add an app" })).toBeDefined();
  // The form of a proof asks for what the user has all the same.
  await press("Remove phone");
  expect(own.getByLabelText("Code from your app")).toBeDefined();
});

test("an app is added with its first code, and the recovery codes are shown once", async () => {
  give();
  await openProfile();
  await press("Add an app");
  write("Your own password", PASSWORD);
  const secret = "MADEUPSECRETOFANAPP"; // pragma: allowlist secret
  const picture = "data:image/svg+xml,made-up";
  server.answers.set(`${OWN}/apps/begin`, { status: 200, body: { secret, picture } });
  await press("Go on");
  expect(screen.getByRole("img", { name: /^The secret/ }).getAttribute("src")).toBe(picture);
  expect(screen.getByText(secret)).toBeDefined();

  write("Name", "phone ");
  write("Code from the app", "123 456");
  server.answers.set(`${OWN}/apps`, { status: 201, body: { codes: CODES } });
  give({ apps: [aFactor("a1", "phone")], recovery_codes_left: 10 });
  await press("Add the app");
  expect(sent()).toEqual([
    ["POST", `${OWN}/apps/begin`, { proof: { password: PASSWORD } }],
    ["POST", `${OWN}/apps`, { name: "phone", code: "123456" }],
  ]);
  expect(card().getByText("phone")).toBeDefined();
  expect(card().getByText("10 recovery codes are left.")).toBeDefined();
  expect(card().getByText(/made-up-1\s+made-up-2/)).toBeDefined();
  await press("I have them");
  expectGone([secret, picture, ...CODES]);
});

test("a passkey is added under a name", async () => {
  giveDevice(answers);
  give({ apps: [], devices: [] });
  await openProfile();
  await press("Add a passkey");
  write("Name", "laptop");
  write("Your own password", PASSWORD);
  server.answers.set(`${OWN}/devices/begin`, { status: 200, body: { challenge: "c" } });
  server.answers.set(`${OWN}/devices`, { status: 201, body: { codes: null } });
  give({ devices: [aFactor("d1", "laptop")], recovery_codes_left: 10 });
  await press("Ask the device");
  expect(sent()).toEqual([
    ["POST", `${OWN}/devices/begin`, { proof: { password: PASSWORD } }],
    ["POST", `${OWN}/devices`, { name: "laptop", passkey: { id: "from the device" } }],
  ]);
  expect(card().getByText("laptop")).toBeDefined();
  expect(screen.queryByText(/^These are your recovery codes/)).toBeNull();
});

test("whoever has a second factor shows it with the password", async () => {
  give({ apps: [aFactor("a1", "phone")], recovery_codes_left: 1 });
  await openProfile();
  expect(card().getByText("One recovery code is left.")).toBeDefined();
  await press("Remove phone");
  write("Your own password", PASSWORD);
  write("Code from your app", "123456");
  give();
  await press("Remove it");
  expect(sent()).toEqual([
    ["DELETE", `${OWN}/apps/a1`, { proof: { password: PASSWORD, code: "123456" } }],
  ]);
  expect(card().queryByText("phone")).toBeNull();
});

test("a code that is refused is said to work once, and only there", async () => {
  give({ apps: [aFactor("a1", "phone")], recovery_codes_left: 3 });
  await openProfile();
  await press("Remove phone");
  const once = () => card().queryByText(/^A code works once/);
  write("Your own password", PASSWORD);
  write("Code from your app", "123456");
  expect(once()).toBeNull();
  const detail = "The password or the second factor is wrong.";
  server.answers.set(`${OWN}/apps/a1`, { status: 403, body: { detail } });
  await press("Remove it");
  expect(screen.getByRole("alert").textContent).toBe(detail);
  expect(once()).not.toBeNull();
  // A recovery code does not come anew each half a minute.
  await press("Use a recovery code");
  expect(once()).toBeNull();
  write("Your own password", PASSWORD);
  write("Recovery code", "made-up-1");
  await press("Remove it");
  await press("Use a code from an app");
  expect(once()).toBeNull();
});

test("new recovery codes take the place of the old ones", async () => {
  give({ apps: [aFactor("a1", "phone")], recovery_codes_left: 0 });
  await openProfile();
  expect(card().getByText("No recovery code is left.")).toBeDefined();
  await press("Make new codes");
  write("Your own password", PASSWORD);
  write("Code from your app", "123456");
  server.answers.set(`${OWN}/recovery-codes`, { status: 200, body: { codes: CODES } });
  await press("Make new codes");
  expect(card().getByText(/^These are your recovery codes/)).toBeDefined();
  await press("I have them");
  expectGone(CODES);
});

test("an address in numbers leads to the one where a passkey works", async () => {
  vi.stubGlobal("location", new URL("http://127.0.0.1:5173/#/profile"));
  give();
  await openProfile();
  expect(card().queryByRole("button", { name: "Add a passkey" })).toBeNull();
  const link = card().getByRole("link", { name: "localhost:5173" });
  expect(link.getAttribute("href")).toBe("http://localhost:5173/#/profile");
});
