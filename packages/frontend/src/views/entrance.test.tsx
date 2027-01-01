import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "../App";
import { FakeServer, Refusal, join, settle } from "../live/fakeServer";
import { FakeSocket } from "../live/fakeSocket";
import { page } from "../live/session";
import { Entrance } from "./Entrance";

const ROBIN = { id: "u1", name: "Robin", role: "administrator" } as const;
const KIM = { id: "u2", name: "Kim", role: "user" } as const;
const IN = { state: "signed_in", user: ROBIN, users_exist: true };
const DUE = { ...IN, state: "password_due" };
const NOBODY = { ...IN, state: "nobody", user: null };
const SESSION = "/api/session";

let server: FakeServer;
const anew = vi.fn<() => void>();

beforeEach(() => {
  server = new FakeServer();
  anew.mockReset();
  vi.spyOn(page, "beginAnew").mockImplementation(anew);
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

async function open() {
  render(
    <Entrance>
      <App />
    </Entrance>,
  );
  await settle();
}

async function openSignedIn() {
  server.gives.set(SESSION, IN);
  await open();
  await join();
}

/** Write into the fields and send the form. */
async function fill(fields: Record<string, string>, button: string) {
  for (const [label, value] of Object.entries(fields)) {
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  }
  fireEvent.click(screen.getByRole("button", { name: button }));
  await settle();
}

function cover() {
  return screen.queryByRole<HTMLDialogElement>("dialog", { name: "Your session ended" });
}

async function endSession() {
  act(() => {
    FakeSocket.to("/api/live/changes").end(4401);
  });
  await settle();
}

test("nobody sees a page before they signed in, and the address stays", async () => {
  server.gives.set(SESSION, NOBODY);
  server.answers.set(SESSION, { status: 200, body: IN });
  window.location.hash = "#/waiting";
  await open();
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Sign in");
  expect(document.title).toBe("Sign in - Officina");
  expect(screen.queryByRole("navigation")).toBeNull();
  // Nothing else is asked before that.
  expect(server.asked).toEqual([SESSION]);
  expect(FakeSocket.all).toHaveLength(0);

  await fill({ Name: " Robin ", Password: "maple orbit seven" }, "Sign in");
  expect(server.sent).toEqual([
    { method: "POST", path: SESSION, body: { name: "Robin", password: "maple orbit seven" } },
  ]);
  await join();
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Waiting for you");
  expect(screen.getByTitle("Account").textContent).toContain("Robin");
  expect(document.documentElement.outerHTML).not.toContain("maple orbit seven");
});

test("a wrong password is refused in the words of the server and goes away", async () => {
  server.gives.set(SESSION, NOBODY);
  const detail = "The name or the password is wrong.";
  server.answers.set(SESSION, { status: 403, body: { detail } });
  await open();
  await fill({ Name: "Robin", Password: "wrong" }, "Sign in");
  expect(screen.getByRole("alert").textContent).toBe(detail);
  expect(screen.getByLabelText<HTMLInputElement>("Name").value).toBe("Robin");
  expect(screen.getByLabelText<HTMLInputElement>("Password").value).toBe("");
});

test("after too many wrong tries the page counts down to the next one", async () => {
  server.gives.set(SESSION, NOBODY);
  server.answers.set(SESSION, {
    status: 429,
    body: { detail: "Too many wrong tries. Try again in 2 seconds." },
    headers: { "Retry-After": "2" },
  });
  await open();
  await fill({ Name: "Robin", Password: "wrong" }, "Sign in");
  const button = screen.getByRole<HTMLButtonElement>("button", { name: "Sign in" });
  expect(button.disabled).toBe(true);
  // The page counts the time itself, so it does not repeat what the server says on it.
  expect(screen.getByRole("alert").textContent).toBe("Too many wrong tries.");
  expect(screen.getByText("The next try counts in 2 seconds.")).toBeDefined();
  await screen.findByText("The next try counts in 1 second.", {}, { timeout: 3_000 });
  await vi.waitFor(
    () => {
      expect(button.disabled).toBe(false);
    },
    { timeout: 3_000 },
  );
  expect(screen.queryByRole("alert")).toBeNull();
});

test("a server with too many sign-ins at once is not taken for a wrong try", async () => {
  server.gives.set(SESSION, NOBODY);
  server.answers.set(SESSION, {
    status: 429,
    body: { detail: "Many sign in at the moment. Try again in 5 seconds." },
    headers: { "Retry-After": "5" },
  });
  await open();
  await fill({ Name: "Robin", Password: "right" }, "Sign in");
  expect(screen.getByRole("alert").textContent).toBe("Many sign in at the moment.");
  expect(screen.getByText("The next try counts in 5 seconds.")).toBeDefined();
});

test.each([
  ["900", "15 minutes"],
  ["121", "3 minutes"],
  ["119", "119 seconds"],
])("a wait of %s seconds is said as %s", async (seconds, said) => {
  server.gives.set(SESSION, NOBODY);
  server.answers.set(SESSION, { status: 429, headers: { "Retry-After": seconds } });
  await open();
  await fill({ Name: "Robin", Password: "wrong" }, "Sign in");
  expect(screen.getByText(`The next try counts in ${said}.`)).toBeDefined();
});

test("whoever signs in with a one-time password sets one of their own first", async () => {
  server.gives.set(SESSION, NOBODY);
  server.answers.set(SESSION, { status: 200, body: DUE });
  await open();
  await fill({ Name: "Robin", Password: "one time" }, "Sign in");
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
    "Set a password of your own",
  );
  expect(FakeSocket.all).toHaveLength(0);
  const field = screen.getByLabelText<HTMLInputElement>("New password");
  expect(field.minLength).toBe(15);
  fireEvent.change(field, { target: { value: "maple orbit se" } });
  expect(screen.getByText("1 more character.")).toBeDefined();

  server.answers.set("/api/me/password", { status: 200, body: IN });
  await fill({ "New password": "maple orbit seven" }, "Set the password");
  expect(server.sent.at(-1)).toEqual({
    method: "PUT",
    path: "/api/me/password",
    body: { new_password: "maple orbit seven" },
  });
  await join();
  expect(screen.getByRole("navigation", { name: "Pages" })).toBeDefined();
});

test("a session that ends before the new password leads back to the sign-in", async () => {
  server.gives.set(SESSION, DUE);
  server.answers.set("/api/me/password", { status: 401 });
  await open();
  await fill({ "New password": "maple orbit seven" }, "Set the password");
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Sign in");
});

test("while no user exists the page names the command that makes the first", async () => {
  server.gives.set(SESSION, { ...NOBODY, users_exist: false });
  await open();
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("No user exists yet");
  expect(screen.getByText("benethos-officina-server users create-admin NAME")).toBeDefined();
  server.gives.set(SESSION, NOBODY);
  await fill({}, "I have made one");
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Sign in");
});

test("a server that does not answer is asked again", async () => {
  vi.useFakeTimers();
  server.gives.set(SESSION, new Refusal(500));
  render(
    <Entrance>
      <App />
    </Entrance>,
  );
  await act(() => vi.advanceTimersByTimeAsync(0));
  expect(screen.getByRole("heading").textContent).toBe("The server cannot be reached");
  server.gives.set(SESSION, NOBODY);
  await act(() => vi.advanceTimersByTimeAsync(3_000));
  expect(screen.getByRole("heading").textContent).toBe("Sign in");
});

test("a server that says nothing of the session shows no page", async () => {
  // The fake server knows no path yet, so it answers as for one that nobody has.
  await open();
  expect(screen.getByRole("heading").textContent).toBe("The server cannot be reached");
  expect(screen.queryByRole("navigation")).toBeNull();
  expect(server.asked).toEqual([SESSION]);
});

test("a page that stands outside the entrance has no user", async () => {
  const { useUser } = await vi.importActual<typeof import("../live/session")>("../live/session");
  function Reads() {
    return useUser().name;
  }
  vi.spyOn(console, "error").mockImplementation(() => undefined);
  expect(() => render(<Reads />)).toThrow("A page stands below the entrance");
});

test("the end of a session hides the page, and the same user goes on where they were", async () => {
  window.location.hash = "#/overview/new";
  await openSignedIn();
  fireEvent.change(screen.getByLabelText("Name"), { target: { value: "parking-fees" } });
  await endSession();
  const above = cover();
  if (above === null) throw new Error("the page is not covered");
  expect(above.open).toBe(true);
  expect(document.title).toBe("Your session ended - Officina");
  expect(above.textContent).toContain("Sign in again as Robin.");
  // The name is known, so the form asks for the password alone.
  expect(within(above).queryByLabelText("Name")).toBeNull();

  const connections = FakeSocket.all.length;
  server.answers.set(SESSION, { status: 200, body: IN });
  await fill({ Password: "maple orbit seven" }, "Sign in");
  expect(server.sent.at(-1)?.body).toEqual({ name: "Robin", password: "maple orbit seven" });
  expect(cover()).toBeNull();
  expect(screen.getByLabelText<HTMLInputElement>("Name").value).toBe("parking-fees");
  expect(document.title).toBe("Overview - Officina");
  // The live connection is joined again.
  expect(FakeSocket.all).toHaveLength(connections + 1);
  expect(anew).not.toHaveBeenCalled();
});

test("a request without a session that counts hides the page too", async () => {
  await openSignedIn();
  server.gives.set("/api/overview/projects", new Refusal(401));
  act(() => {
    FakeSocket.to("/api/live/changes").end(1006);
  });
  expect(cover()).toBeNull();
  await vi.waitFor(
    () => {
      expect(FakeSocket.all.length).toBeGreaterThan(1);
    },
    { timeout: 2_000 },
  );
  await join();
  expect(cover()?.open).toBe(true);
});

test("for another user the page begins anew", async () => {
  await openSignedIn();
  await endSession();
  await fill({}, "Sign in as someone else");
  expect(anew).toHaveBeenCalledOnce();

  // The server can also give another user than the one who was asked for.
  server.answers.set(SESSION, { status: 200, body: { ...IN, user: KIM } });
  await fill({ Password: "maple orbit seven" }, "Sign in");
  expect(anew).toHaveBeenCalledTimes(2);
  expect(cover()).not.toBeNull();
});

async function comeBack() {
  act(() => {
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await settle();
}

test("whoever comes back to the tab finds it as the other tabs left the session", async () => {
  await openSignedIn();
  await comeBack();
  expect(cover()).toBeNull();
  expect(anew).not.toHaveBeenCalled();

  // The session ended in another tab, and the same user signed in there again.
  server.gives.set(SESSION, NOBODY);
  await comeBack();
  expect(cover()?.open).toBe(true);
  server.gives.set(SESSION, IN);
  await comeBack();
  expect(cover()).toBeNull();
  expect(anew).not.toHaveBeenCalled();

  server.gives.set(SESSION, { ...IN, user: KIM });
  await comeBack();
  expect(anew).toHaveBeenCalledOnce();
});

test("a server that does not answer to that changes nothing at the page", async () => {
  await openSignedIn();
  server.gives.set(SESSION, new Refusal(500));
  await comeBack();
  expect(cover()).toBeNull();
  expect(anew).not.toHaveBeenCalled();
});

async function signOut() {
  fireEvent.click(screen.getByTitle("Account"));
  fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
  await settle();
}

test("the menu of the account ends the session, and the page begins anew", async () => {
  await openSignedIn();
  expect(screen.getByTitle("Account").textContent).toContain("Administrator");
  await signOut();
  expect(server.sent).toEqual([{ method: "DELETE", path: SESSION, body: undefined }]);
  expect(anew).toHaveBeenCalledOnce();
});

test("a sign-out that did not work is no sign-out", async () => {
  await openSignedIn();
  server.answers.set(SESSION, { status: 500 });
  await signOut();
  expect(anew).not.toHaveBeenCalled();
  expect(screen.getByTitle("Account").textContent).toContain(
    "Not signed out. The server answered 500.",
  );
});
