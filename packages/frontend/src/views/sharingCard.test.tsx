// Who has access to a chat or a project, and what its owner does there.

import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { ChangesProvider } from "../live/changes";
import { FakeServer, Refusal, join, settle } from "../live/fakeServer";
import { FakeSocket } from "../live/fakeSocket";
import type { Access, Member } from "../live/members";
import { UserContext } from "../live/session";
import { SharingCard } from "./SharingCard";
import type { Level, SharingProps } from "./SharingCard";

const ROBIN = { id: "u1", name: "Robin" };
const KIM = { id: "u2", name: "Kim" };
const ALEX = { id: "u3", name: "Alex" };

const CHAT = "/api/chats/c1";
const PROJECT = "/api/projects/parking";

const READ: Level = { access: "read", label: "Reading", says: "They read all of it." };
const WRITE: Level = { access: "write", label: "Writing", says: "They operate the agents." };

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
  server.gives.set("/api/users/active", { users: [ALEX, KIM, ROBIN] });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function member(user: typeof KIM, access: Access = "read"): Member {
  return { user, access, shared_at: "2026-01-02T03:04:05Z" };
}

function give(members: Member[], at = CHAT) {
  server.gives.set(`${at}/members`, { members });
}

interface Opened extends Partial<SharingProps> {
  /** Who reads the page. */
  as?: typeof ROBIN;
}

async function open({ as = ROBIN, ...props }: Opened = {}) {
  render(
    <UserContext value={{ ...as, role: "user" }}>
      <ChangesProvider>
        <SharingCard
          at={CHAT}
          thing="chat"
          owner={ROBIN}
          levels={[READ]}
          mayChange={as.id === ROBIN.id}
          {...props}
        />
      </ChangesProvider>
    </UserContext>,
  );
  await join();
}

async function press(name: string) {
  fireEvent.click(screen.getByRole("button", { name }));
  await settle();
}

async function pick(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
  await settle();
}

function rows() {
  const list = screen.queryByRole("list", { name: "Users with access" });
  return list === null ? [] : within(list).getAllByRole("listitem");
}

function choices(label: string) {
  return [...screen.getByLabelText<HTMLSelectElement>(label).options].map(({ text }) => text);
}

test("the owner sees who has access and shares a chat for reading", async () => {
  give([member(KIM)]);
  await open();
  expect(screen.getByText("You own this chat.")).toBeTruthy();
  expect(rows().map((row) => row.querySelector(".what")?.textContent)).toEqual([
    expect.stringMatching(/^KimReading, since /),
  ]);
  // The owner and who has an access are not offered.
  expect(choices("User")).toEqual(["Pick a user", "Alex"]);
  // With one level there is nothing to choose, and it says what it means.
  expect(screen.queryByLabelText("Access")).toBeNull();
  expect(screen.getByText("They read all of it.")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Change the access of Kim" })).toBeNull();
  expect(screen.getByRole<HTMLButtonElement>("button", { name: "Share" }).disabled).toBe(true);

  await pick("User", ALEX.id);
  give([member(ALEX), member(KIM)]);
  await press("Share");
  expect(server.sent).toEqual([
    { method: "PUT", path: `${CHAT}/members/u3`, body: { access: "read" } },
  ]);
  // The list is loaded again, and nobody is left to share with.
  expect(rows()).toHaveLength(2);
  expect(choices("User")).toEqual(["There is no other user"]);
});

test("the owner of a project chooses between two levels and changes one", async () => {
  give([member(KIM)], PROJECT);
  await open({ at: PROJECT, thing: "project", levels: [READ, WRITE] });
  expect(screen.getByText("You own this project.")).toBeTruthy();
  expect(choices("Access")).toEqual(["Reading", "Writing"]);
  expect(screen.getByLabelText("Access").getAttribute("aria-describedby")).not.toBeNull();
  expect(screen.getByText("They read all of it.")).toBeTruthy();
  await pick("Access", "write");
  expect(screen.getByText("They operate the agents.")).toBeTruthy();
  await pick("User", ALEX.id);
  await press("Share");
  expect(server.sent).toEqual([
    { method: "PUT", path: `${PROJECT}/members/u3`, body: { access: "write" } },
  ]);

  // The change of an access offers the other level alone.
  await press("Change the access of Kim");
  const form = within(screen.getByRole("form", { name: "Change the access of Kim" }));
  expect(form.getByText("They operate the agents.")).toBeTruthy();
  give([member(KIM, "write")], PROJECT);
  await press("Change the access");
  expect(server.sent.at(-1)).toEqual({
    method: "PUT",
    path: `${PROJECT}/members/u2`,
    body: { access: "write" },
  });
  expect(screen.queryByRole("form", { name: "Change the access of Kim" })).toBeNull();
  expect(rows()[0]?.textContent).toContain("Writing, since ");
});

test("the end of an access asks first and says what stays", async () => {
  give([member(KIM)]);
  await open();
  await press("End the access of Kim");
  expect(
    screen.getByText(
      "End the access of Kim? Kim can then no longer open this chat. " +
        "What was read or downloaded stays with that user.",
    ),
  ).toBeTruthy();
  await press("Keep it");
  expect(server.sent).toEqual([]);

  await press("End the access of Kim");
  give([]);
  await press("End the access");
  expect(server.sent).toEqual([
    { method: "DELETE", path: `${CHAT}/members/u2`, body: undefined },
  ]);
  expect(rows()).toEqual([]);
  expect(screen.getByText("Nobody else has access.")).toBeTruthy();
});

test.each([
  ["a reader", CHAT, "chat" as const, "read" as const],
  ["a writer", PROJECT, "project" as const, "write" as const],
])("%s reads the list and changes nothing", async (_, at, thing, access) => {
  give([member(ALEX), member(KIM, access)], at);
  await open({ as: KIM, at, thing, levels: [READ, WRITE] });
  expect(screen.getByText(`Robin owns this ${thing}.`)).toBeTruthy();
  expect(screen.getByText("Only the owner changes who has access.")).toBeTruthy();
  expect(rows().map((row) => row.querySelector(".what")?.firstChild?.textContent)).toEqual([
    "Alex",
    "You",
  ]);
  expect(screen.queryByRole("button")).toBeNull();
  expect(screen.queryByRole("form")).toBeNull();
  // Nothing asks for the names of the users.
  expect(server.asked).toEqual([`${at}/members`]);
});

test("a level that cannot be chosen is still named", async () => {
  give([member(KIM, "write")]);
  await open();
  expect(rows()[0]?.textContent).toContain("Writing, since ");
  await press("Change the access of Kim");
  const form = within(screen.getByRole("form", { name: "Change the access of Kim" }));
  expect(form.getByText("They read all of it.")).toBeTruthy();
  await press("Cancel");
  expect(screen.queryByRole("form", { name: "Change the access of Kim" })).toBeNull();
  expect(server.sent).toEqual([]);
});

test.each([
  [403, "Only the owner shares a chat."],
  [404, "Unknown chat."],
  [409, "This user is switched off."],
])("a refusal with %i is said, and the list is loaded again", async (status, detail) => {
  give([member(KIM)]);
  server.answers.set(`${CHAT}/members/u3`, { status, body: { detail } });
  server.answers.set(`${CHAT}/members/u2`, { status, body: { detail } });
  await open();

  await pick("User", ALEX.id);
  const before = server.asked.filter((path) => path === `${CHAT}/members`).length;
  await press("Share");
  expect(screen.getByRole("alert").textContent).toBe(detail);
  expect(server.asked.filter((path) => path === `${CHAT}/members`)).toHaveLength(before + 1);
  // Who was picked stays picked, to try again.
  expect(screen.getByLabelText<HTMLSelectElement>("User").value).toBe(ALEX.id);

  await press("End the access of Kim");
  await press("End the access");
  expect(screen.getAllByRole("alert").map(({ textContent }) => textContent)).toEqual([
    detail,
    detail,
  ]);
});

test("a thing that the server does not know says that the list cannot be loaded", async () => {
  server.gives.set(`${CHAT}/members`, new Refusal(404, { detail: "Unknown chat." }));
  await open();
  expect(screen.getByRole("alert").textContent).toBe(
    "This could not be loaded. Load the page again.",
  );
  expect(screen.queryByRole("button")).toBeNull();
});

test("opened as a question, the card is put away by its button and by Escape", async () => {
  give([]);
  const putAway = vi.fn();
  await open({ putAway });
  const card = screen.getByRole("article", { name: "Who has access" });
  fireEvent.keyDown(card, { key: "Escape" });
  await press("Close");
  expect(putAway).toHaveBeenCalledTimes(2);
});

test("as a part of a page the card has no button to close it", async () => {
  give([]);
  await open();
  expect(screen.getByRole("region", { name: "Who has access" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Close" })).toBeNull();
});

test.each([
  [CHAT, { what: "thread", thread_id: "c1" }, { what: "thread", thread_id: "c2" }],
  [
    PROJECT,
    { what: "project", project_id: "parking" },
    { what: "project", project_id: "harbour" },
  ],
])("the list of %s loads again on news of it alone", async (at, news, other) => {
  give([], at);
  await open({ at });
  give([member(KIM)], at);
  const tell = async (change: object) => {
    act(() => {
      FakeSocket.to("/api/live/changes").send(change);
    });
    await settle();
  };

  await tell(other);
  expect(rows()).toHaveLength(0);
  await tell(news);
  expect(rows()).toHaveLength(1);
});
