// Every page names the person who did something in one form.

import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "../App";
import type { Event, NamedUser } from "../api/types";
import {
  FakeServer,
  aFile,
  aProject,
  aRun,
  aRunOf,
  aThread,
  aThreadInPage,
  aThreadPage,
  anAgent,
  join,
} from "../live/fakeServer";
import type { Entry } from "../live/compaction";
import { UserContext } from "../live/session";
import { AskToCompact } from "./AskToCompact";
import { CommandsOf } from "./CommandsOf";
import { EventView } from "./EventView";
import { anEntry, step } from "./fakeEntries";
import { OnTheWay } from "./OnTheWay";
import { Origin } from "./Origin";
import { StoryOf } from "./StoryOf";
import { knownOf } from "./ofPoints";

const ROBIN = { id: "u1", name: "Robin", administrator: true };
const OWN: NamedUser = { id: "u1", name: "Robin" };
const KIM: NamedUser = { id: "u2", name: "Kim" };
const REMOVED: NamedUser = { id: "u3", name: null };

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
  server.gives.set("/api/projects/parking", aProject("parking"));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

function shown(part: React.ReactNode): string {
  const { container, unmount } = render(<UserContext value={ROBIN}>{part}</UserContext>);
  const text = container.textContent;
  unmount();
  return text;
}

async function open(address: string) {
  window.location.hash = address;
  render(
    <UserContext value={ROBIN}>
      <App />
    </UserContext>,
  );
  await join();
}

function page() {
  return within(screen.getByRole("main"));
}

/** The texts that somebody entered, each with its side and who entered it. */
function said() {
  return [...document.querySelectorAll(".said")].map((one) => [
    one.className,
    one.querySelector("small")?.textContent.split(",")[0],
  ]);
}

const frame = {
  position: 2,
  contract: 6 as const,
  id: "event-2",
  run_id: "one",
  agent_id: "a",
  turn: 1,
  seq: 2,
  time: "2026-01-02T03:04:05Z",
};

function wrote(by_user: NamedUser | null, kind: "message_taken" | "message_not_taken"): Entry {
  return { ...frame, kind, by_user, data: { id: "m", text: { text: "Use euros.", cut: false } } };
}

const asked: Extract<Event, { kind: "tool_called" }> = {
  ...frame,
  position: 1,
  kind: "tool_called",
  data: { tool: "ask_above", call_id: "c", arguments: { text: '{"question":"Which?"}', cut: false } },
};

const command: typeof asked = {
  ...asked,
  data: { ...asked.data, tool: "run_command", arguments: { text: '{"command":"make"}', cut: false } },
};

function decided(by_user: NamedUser | null): Extract<Event, { kind: "command_checked" }> {
  return {
    ...frame,
    kind: "command_checked",
    by_user,
    data: {
      call_id: "c",
      stage: "person",
      verdict: "allow",
      reason: { text: "", cut: false },
      input_tokens: 0,
      output_tokens: 0,
    },
  };
}

test.each([
  ["another user", KIM, "Kim", "Kim"],
  ["the own user", OWN, "You", "you"],
  ["a user who was removed", REMOVED, "A removed user", "a removed user"],
  ["nobody that the server knows", null, "A person", "a person"],
])("an event names %s", (_, user, first, inside) => {
  const view = (event: Entry) => shown(<EventView event={event} last={false} />);
  expect(view(wrote(user, "message_taken"))).toContain(`${first} wrote to the agent`);
  expect(view(wrote(user, "message_not_taken"))).toContain(`A message from ${inside} came too late`);
  expect(view(decided(user))).toContain(`${first} allowed the command`);
  expect(shown(<EventView event={command} check={decided(user)} last={false} />)).toContain(
    `${first} allowed the command.`,
  );
  expect(shown(<CommandsOf events={[command, decided(user)]} />)).toContain(
    `allowed by ${inside}`,
  );
});

test("the end of a pause names who ended it, and nobody when the server did", () => {
  const event: Entry = { ...frame, kind: "agent_went_on", data: { reason: "provider_away" } };
  const view = (user?: NamedUser) =>
    shown(<EventView event={event} endedBy={user} last={false} />);
  expect(view(KIM)).toContain("Kim ended its pause. It goes on after");
  expect(view(OWN)).toContain("You ended its pause.");
  expect(view(REMOVED)).toContain("A removed user ended its pause.");
  expect(view()).toContain("Its pause is over. It goes on after");
});

test("an answer names who gave it, and an old one stays as it was", () => {
  const answer = (by_user: NamedUser | null) => ({
    ...frame,
    kind: "tool_returned" as const,
    by_user,
    data: { tool: "ask_above", call_id: "c", succeeded: true, result: { text: "Two.", cut: false } },
  });
  const view = (user: NamedUser | null) =>
    shown(<EventView event={asked} result={answer(user)} last={false} />);
  expect(view(KIM)).toContain("Kim answered.");
  expect(view(REMOVED)).toContain("A removed user answered.");
  expect(view(null)).not.toContain("answered");
});

test("what waits for an agent names another user alone", () => {
  const time = "2026-01-02T03:04:05Z";
  const waits = (by_user: NamedUser | null) =>
    shown(<OnTheWay messages={[{ id: "m", text: "Use euros.", time, by_user }]} />);
  expect(waits(KIM)).toBe("On the way from KimUse euros.");
  expect(waits(OWN)).toBe("On the wayUse euros.");
  expect(waits(null)).toBe("On the wayUse euros.");
  const wish = (by_user: NamedUser | null) => {
    const agent = anAgent("a", null, {
      compaction_wish: { keep: null, time, begun: false, by_user },
    });
    return shown(<AskToCompact agent={agent} name="a" under={false} stay={vi.fn()} />);
  };
  expect(wish(KIM)).toContain("Kim asked for a compaction");
  expect(wish(OWN)).toContain("You asked for a compaction");
  expect(wish(null)).toContain("You asked for a compaction");
});

test("an entry of the memory names who wrote it and who decided", () => {
  const entry = anEntry(12, {
    found_by: null,
    state: "blocked",
    steps: [
      step("written", "person", 10, { by_user: KIM }),
      step("reworded", "person", 12, { by_user: OWN }),
      step("blocked", "person", 14, { by_user: REMOVED }),
    ],
  });
  expect(shown(<Origin point={entry} />)).toContain("Written by Kim");
  const story = shown(<StoryOf point={entry} known={knownOf([entry], [])} />);
  expect(story).toContain("Kim wrote it");
  expect(story).toContain("You changed it");
  expect(story).toContain("A removed user blocked it");
});

test("a task of another user stands on the other side with the name", async () => {
  server.gives.set("/api/threads/cars", aThread("cars", { opened_by_user: KIM }));
  server.gives.set("/api/threads/cars/runs", [
    aRunOf("cars", 1, { state: "finished", entered_by_user: KIM }),
    aRunOf("cars", 2, { state: "finished", entered_by_user: OWN }),
    aRunOf("cars", 3, { state: "finished", entered_by_user: REMOVED }),
    aRunOf("cars", 4, { state: "finished" }),
  ]);
  await open("#/threads/cars");
  expect(page().getByText("Kim opened it.")).toBeTruthy();
  expect(said()).toEqual([
    ["said theirs", "Task 1 from Kim"],
    ["said mine", "Task 2"],
    ["said theirs", "Task 3 from a removed user"],
    ["said mine", "Task 4"],
  ]);
});

test("a closed thread names the user who closed it", async () => {
  const closed = { state: "closed", opened_by_user: OWN } as const;
  server.gives.set("/api/threads/cars", aThread("cars", { ...closed, closed_by_user: KIM }));
  server.gives.set("/api/threads/signs", aThread("signs", { ...closed, closed_by_user: OWN }));
  server.gives.set("/api/threads/fees", aThread("fees", { ...closed, closed_by_user: null }));
  for (const id of ["cars", "signs", "fees"]) server.gives.set(`/api/threads/${id}/runs`, []);
  await open("#/threads/cars");
  expect(page().getByText("Kim closed the thread. It takes no more tasks.")).toBeTruthy();
  cleanup();
  await open("#/threads/signs");
  expect(page().getByText("You closed the thread. It takes no more tasks.")).toBeTruthy();
  cleanup();
  await open("#/threads/fees");
  expect(page().getByText("The thread is closed. It takes no more tasks.")).toBeTruthy();
});

test("the text of another user in a chat has the name", async () => {
  const inChat = { project_id: null, project: null, state: "finished" } as const;
  server.gives.set("/api/chats/c1", {
    id: "c1",
    title: "Fees",
    opened_at: "2026-01-02T03:04:05Z",
    opened_by_user: KIM,
    runs: [
      aRunOf("c1", 1, { ...inChat, entered_by_user: KIM }),
      aRunOf("c1", 2, { ...inChat, entered_by_user: OWN }),
      aRunOf("c1", 3, inChat),
    ],
  });
  await open("#/chats/c1");
  expect(said()).toEqual([
    ["said theirs", "Kim"],
    ["said mine", "You"],
    ["said mine", "You"],
  ]);
});

test("a closed thread says who took its result", async () => {
  const see = async (confirmed_by_user: NamedUser | null, state: "brought_in" | "not_asked") => {
    server.gives.set(
      "/api/threads/cars",
      aThread("cars", {
        state: "closed",
        result: { state, commit: null, start_branch: null, confirmed_by_user },
      }),
    );
    cleanup();
    await open("#/threads/cars");
    return page().getByRole("region", { name: "Result of the thread" }).textContent;
  };
  server.gives.set(
    "/api/projects/parking",
    aProject("parking", { repository: "parking", moves_start: true }),
  );
  const run = { state: "finished", branch: "officina/a", commit: "2222222bbbb" } as const;
  server.gives.set("/api/threads/cars/runs", [aRunOf("cars", 1, run)]);
  expect(await see(KIM, "brought_in")).toContain("Kim took the result.");
  expect(await see(OWN, "brought_in")).toContain("You took the result.");
  expect(await see(REMOVED, "brought_in")).toContain("A removed user took the result.");
  expect(await see(null, "brought_in")).not.toContain("took the result.");
  // It was taken while the project brought nothing in.
  const beside = await see(KIM, "not_asked");
  expect(beside).toContain("taken while this project brought none in");
  expect(beside).not.toContain("Nobody took");
  expect(page().getByRole("button", { name: "Bring it in" })).toBeTruthy();
  expect(await see(null, "not_asked")).toContain("Nobody took the result.");
});

test("the list of the threads names who opened each", async () => {
  server.gives.set(
    "/api/projects/parking/threads/page?state=open",
    aThreadPage([
      aThreadInPage("a", { opened_by_user: KIM }),
      aThreadInPage("b", { opened_by_user: OWN }),
      aThreadInPage("c"),
    ]),
  );
  await open("#/projects/parking/threads");
  const list = page().getAllByRole("link").map((one) => one.textContent).join("\n");
  expect(list).toContain("Opened by Kim.");
  expect(list).toContain("Opened by you.");
  expect(list).toContain("Opened by a person.");
});

test("a run says who entered it and who stopped it", async () => {
  server.gives.set(
    "/api/runs/one",
    aRun("one", { state: "stopped", entered_by_user: KIM, stopped_by_user: OWN }),
  );
  await open("#/runs/one");
  expect(page().getByText(/Entered by Kim/).textContent).toMatch(/\. You stopped it\.$/);
  expect(said()).toEqual([["said theirs", "Task from Kim"]]);
});

test("a file names who saved it and who removed it", async () => {
  const ofPerson = { run_id: null, thread_id: null, thread: null, belongs_to: "results" } as const;
  server.giveFiles("parking", [
    aFile("plan.md", { ...ofPerson, by_user: KIM }),
    aFile("old.md", ofPerson),
  ]);
  const removed = {
    kind: "text/markdown",
    belongs_to: "results",
    size: 10,
    versions: 1,
    removed_at: "2026-01-02T03:04:05Z",
    gone_at: "2026-02-01T03:04:05Z",
    name_taken: false,
  };
  server.gives.set("/api/projects/parking/removed-files?belongs_to=results", {
    files: [
      { ...removed, id: "1", name: "a.md", removed_by: "person", removed_by_user: KIM },
      { ...removed, id: "2", name: "b.md", removed_by: "coordinator", removed_by_user: null },
      { ...removed, id: "3", name: "c.md", removed_by: "person", removed_by_user: null },
      { ...removed, id: "4", name: "d.md", removed_by: null, removed_by_user: null },
    ],
    more: false,
    total: 4,
  });
  await open("#/projects/parking/results");
  const rows = (name: string) =>
    within(page().getByRole("list", { name }))
      .getAllByRole("listitem")
      .map((one) => one.textContent);
  expect(rows("Results")[0]).toContain("by Kim");
  expect(rows("Results")[1]).toContain("by a person");
  const [first, second, third, last] = rows("Removed files");
  expect(first).toContain("removed by Kim ");
  expect(second).toContain("removed by the coordinator ");
  expect(third).toContain("removed by a person ");
  expect(last).not.toContain("removed by");
});
