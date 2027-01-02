// A stand-in for the HTTP API of the server, for the tests.

import { act } from "@testing-library/react";
import { vi } from "vitest";

import type { RepositoryPack } from "../api/repositoryPack";
import type { components } from "../api/schema";
import type {
  Agent,
  Change,
  ChatInList,
  ChatPage,
  Clearing,
  FileGroup,
  FilePage,
  HeldLine,
  KeptSettings,
  MemoryArchive,
  OpenPoint,
  Point,
  PointPage,
  PointQuestion,
  Project,
  ProjectFile,
  ProjectInList,
  ProjectList,
  ResultNotThere,
  ResultToConfirm,
  Run,
  RunOfThread,
  Skill,
  SkillList,
  Thread,
  ThreadInPage,
  ThreadPage,
  PausedForPerson,
  WaitingForPerson,
} from "../api/types";
import { FakeSocket, installFakeSocket } from "./fakeSocket";

interface Answer {
  status: number;
  body?: unknown;
  headers?: Record<string, string>;
  /** What happens while the request is under way. */
  during?: () => void;
}

interface Sent {
  method: string;
  path: string;
  body: unknown;
}

/** The content of a file. A path gives it as it is, and everything else as JSON. */
export class Content {
  constructor(readonly content: string | Uint8Array<ArrayBuffer>) {}
}

/** What a path gives when the server refuses it, as without a session. */
export class Refusal {
  constructor(
    readonly status: number,
    readonly body: unknown = null,
  ) {}
}

/**
 * What a server has for every project, thread and user, and no test needs to say when it
 * is empty. A page says of a missing list that it cannot be loaded.
 */
const EMPTY: readonly (readonly [RegExp, unknown])[] = [
  [/^\/api\/projects\/[^/]+\/removed-files\?belongs_to=/, { files: [], total: 0, more: false }],
  [/^\/api\/projects\/[^/]+\/notes$/, []],
  [/^\/api\/projects\/[^/]+\/members$/, { members: [] }],
  [/^\/api\/threads\/[^/]+\/points\?/, []],
];

/**
 * Gives what a test put under a path, and keeps what was sent. A test puts a long list whole
 * under its path with the filter alone. It is given in parts, as the server does it.
 */
export class FakeServer {
  /** What a path gives. A path that is missing here does not exist. */
  readonly gives = new Map<string, unknown>([
    ["/api/projects", []],
    ["/api/chats", aChatPage([])],
    ["/api/overview/projects", aProjectList([])],
    ["/api/runs?at_work=true", []],
    ["/api/waiting", []],
    ["/api/waiting/lines", []],
    ["/api/waiting/results", []],
    ["/api/waiting/pauses", []],
    ["/api/waiting/points", []],
    ["/api/me/sessions", { sessions: [] }],
    ["/api/me/tokens", { tokens: [] }],
    ["/api/me/sign-ins", { entries: [], older: false, total: 0 }],
    ["/api/users/active", { users: [] }],
  ]);
  /** The answers to the requests that change something, by their path. */
  readonly answers = new Map<string, Answer>();
  readonly sent: Sent[] = [];
  readonly asked: string[] = [];

  constructor() {
    installFakeSocket();
    vi.stubGlobal("fetch", (path: string, request?: RequestInit) =>
      Promise.resolve(this.answer(path, request)),
    );
  }

  /** Give a project these files: each on its side, and each under a path of its own. */
  giveFiles(project: string, files: ProjectFile[]) {
    const path = `/api/projects/${project}`;
    for (const side of ["attachments", "results"] as const) {
      const ofSide = files.filter((one) => one.belongs_to === side);
      this.gives.set(`${path}/${side}`, aFilePage(ofSide));
    }
    for (const file of files) this.gives.set(`${path}/files/${file.name}`, [file]);
  }

  /** What stands under a path, or the part of a long list that the path names. */
  private given(path: string): unknown {
    const { pathname, searchParams: asked } = new URL(path, "http://localhost");
    if (this.gives.has(path)) return partOf(this.gives.get(path), new URLSearchParams());
    const part = new URLSearchParams();
    // A list reads the first three. The last one changes with the day of the test.
    for (const name of ["most", "after", "skip", "day_began"]) {
      const value = asked.get(name);
      if (value !== null) part.set(name, value);
      asked.delete(name);
    }
    if (part.size === 0) return undefined;
    const filter = asked.toString();
    return partOf(this.gives.get(filter === "" ? pathname : `${pathname}?${filter}`), part);
  }

  private answer(path: string, request?: RequestInit): Response {
    const method = request?.method ?? "GET";
    if (method === "GET") {
      this.asked.push(path);
      const put = this.given(path);
      // A test can put `null`, which is an answer of the server.
      const given = put !== undefined ? put : EMPTY.find(([form]) => form.test(path))?.[1];
      if (given === undefined) return new Response(null, { status: 404 });
      if (given instanceof Refusal) {
        return Response.json(given.body, { status: given.status });
      }
      return given instanceof Content ? new Response(given.content) : Response.json(given);
    }
    // A file is sent as it is, everything else as JSON.
    const body: unknown =
      typeof request?.body === "string"
        ? JSON.parse(request.body)
        : (request?.body ?? undefined);
    this.sent.push({ method, path, body });
    const answer: Answer = this.answers.get(path) ?? { status: 204 };
    answer.during?.();
    return new Response(
      answer.body === undefined ? null : JSON.stringify(answer.body),
      { status: answer.status, headers: answer.headers },
    );
  }
}

/** The rows of a list, and the word that says whether others follow. */
const LISTS = [
  ["points", "older"],
  ["threads", "older"],
  ["chats", "older"],
  ["files", "more"],
  ["entries", "older"],
] as const;

/** The part of a long list that a request names. What is no list is given as it is. */
function partOf(whole: unknown, asked: URLSearchParams): unknown {
  if (Array.isArray(whole)) {
    // The points of a run or a thread, the oldest first. Without a number they come whole.
    const after = Number(asked.get("after") ?? 0);
    if (!asked.has("most")) return whole;
    const points = whole as Point[];
    return points.filter(({ id }) => id > after).slice(0, Number(asked.get("most")));
  }
  const page = (whole ?? {}) as Record<string, unknown>;
  const [name, further] = LISTS.find(([one]) => Array.isArray(page[one])) ?? [];
  if (name === undefined) return whole;
  const rows = page[name] as { id?: string | number; number?: number }[];
  const last = rows.findIndex(({ id, number }) => String(id ?? number) === asked.get("after"));
  const from = Number(asked.get("skip") ?? last + 1);
  const until = from + Number(asked.get("most") ?? 20);
  if (from === 0 && until >= rows.length) return whole;
  return { ...page, [name]: rows.slice(from, until), [further]: until < rows.length };
}

/** Let everything end that a test has begun. */
export async function settle() {
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
}

/** The live connection of the lists stands. They load. */
export async function join() {
  act(() => FakeSocket.to("/api/live/changes").onopen?.());
  await settle();
}

export async function tell(change: Partial<Change> & Pick<Change, "what">) {
  act(() => {
    FakeSocket.to("/api/live/changes").send({
      run_id: null,
      thread_id: null,
      project_id: null,
      ...change,
    });
  });
  await settle();
}

export function aRun(id: string, changes: Partial<Run> = {}): Run {
  return {
    id,
    task: `task ${id}`,
    state: "opened",
    entered_by: "person",
    thread_id: "fees",
    place: 1,
    thread: "thread fees",
    project_id: "parking",
    project: "parking",
    start_branch: null,
    start_commit: null,
    remote_branch: null,
    remote_commit: null,
    purpose: null,
    branch: null,
    commit: null,
    opened_at: "2026-01-02T03:04:05Z",
    entered_by_user: null,
    stopped_by_user: null,
    ...changes,
  };
}

/** One version of a file, saved by a person unless a test says otherwise. */
export function aFile(name: string, changes: Partial<ProjectFile> = {}): ProjectFile {
  return {
    name,
    version: 1,
    size: 2_340,
    kind: "text/csv",
    saved_at: "2026-01-02T03:04:05Z",
    belongs_to: changes.run_id == null ? "attachments" : "results",
    run_id: null,
    thread_id: null,
    thread: null,
    by_coordinator: false,
    copy_of: null,
    by_user: null,
    ...changes,
  };
}

/** The files of one side. The counts are theirs, unless a test names others. */
export function aFilePage(files: ProjectFile[], changes: Partial<FilePage> = {}): FilePage {
  const by_group = { picture: 0, document: 0, table: 0, text: 0, other: 0 };
  for (const { name } of files) by_group[GROUPS[name.split(".").at(-1) ?? ""] ?? "other"] += 1;
  return { files, more: false, total: files.length, by_group, ...changes };
}

/** The groups of the endings that the tests use. */
const GROUPS: Partial<Record<string, FileGroup>> = {
  png: "picture",
  svg: "picture",
  pdf: "document",
  docx: "document",
  csv: "table",
  xlsx: "table",
  md: "text",
  txt: "text",
};

export function aProject(name: string, changes: Partial<Project> = {}): Project {
  return {
    id: name,
    name,
    owner: { id: "user-1", name: "Ada" },
    access: "owner",
    shared: false,
    repository: null,
    makes_repository: false,
    description: "",
    instructions: "",
    start_branch: null,
    remote: null,
    git_server: null,
    has_credential: false,
    credential_by_user: null,
    lasting_branches: false,
    coordinator: null,
    coordinator_model: null,
    notices: true,
    threads_at_work: 3,
    papers: [],
    results: "auto",
    questions: "auto",
    memory: "auto",
    pinned_size: 4000,
    thread_points_size: 2000,
    directory_size: 2000,
    archive_size: 10_000_000,
    created_at: "2026-01-02T03:04:05Z",
    archived_at: null,
    links: [],
    skills: "all",
    ...changes,
  };
}

/** A pack of a repository that is ready. */
export function aPack(changes: Partial<RepositoryPack> = {}): RepositoryPack {
  return {
    state: "ready",
    asked_at: "2026-01-02T03:04:05Z",
    changed_at: "2026-01-02T03:05:05Z",
    wanted: null,
    states: null,
    branch: "main",
    commit: "0123456789abcdef0123456789abcdef01234567",
    committed_at: "2026-01-01T09:00:00Z",
    size: 1_200_000,
    left_out: [],
    more_left_out: 0,
    reason: null,
    gone_at: "2026-01-03T03:05:05Z",
    ...changes,
  };
}

/** A pack of which nothing is known yet, as while it waits. */
export function aPackAtWork(changes: Partial<RepositoryPack> = {}): RepositoryPack {
  return aPack({
    state: "waiting",
    branch: null,
    commit: null,
    committed_at: null,
    size: null,
    gone_at: null,
    ...changes,
  });
}

/** A project as the list of projects gives it, with how it stands. */
export function aProjectInList(
  name: string,
  changes: Partial<ProjectInList> = {},
): ProjectInList {
  return {
    ...aProject(name),
    archived_at: null,
    links: [],
    memory: "auto",
    pinned_size: 4000,
    thread_points_size: 2000,
    directory_size: 2000,
    archive_size: 10_000_000,
    standing: "at_rest",
    questions_waiting: 0,
    commands_waiting: 0,
    pauses_waiting: 0,
    lines_waiting: 0,
    results_waiting: 0,
    points_waiting: 0,
    archive_full: false,
    threads_waiting: 0,
    runs_working: 0,
    threads_working: 0,
    threads_outside: 0,
    last_run_at: null,
    ...changes,
  };
}

/** A list of projects. Without counts of its own every project in it is at rest. */
export function aProjectList(
  projects: ProjectInList[],
  counts: Partial<ProjectList["by_state"]> = {},
): ProjectList {
  const every = projects.length;
  return {
    projects,
    by_state: {
      every,
      needs_person: 0,
      working: 0,
      at_rest: every,
      archived: 0,
      ...counts,
    },
  };
}

/** A question in a chat, unless a test names the project. */
export function aQuestion(
  runId: string,
  changes: Partial<WaitingForPerson> = {},
): WaitingForPerson {
  return {
    agent_id: `agent of ${runId}`,
    agent: "dispatcher",
    question: "Which one?",
    command: null,
    since: "2026-01-02T03:04:05Z",
    run_id: runId,
    task: `task ${runId}`,
    place: 1,
    thread_id: "fees",
    thread: "thread fees",
    project_id: null,
    project: null,
    ...changes,
  };
}

/** An agent of a run that is paused until a person ends that. */
export function aWaitingPause(
  runId: string,
  changes: Partial<PausedForPerson> = {},
): PausedForPerson {
  return {
    agent_id: `agent of ${runId}`,
    agent: "reader",
    pause_reason: "money",
    since: "2026-01-02T03:04:05Z",
    run_id: runId,
    task: `task ${runId}`,
    place: 1,
    thread_id: "fees",
    thread: "thread fees",
    project_id: null,
    project: null,
    ...changes,
  };
}

/** A point that an agent of a run marked and nobody was handed yet. */
export function aPoint(
  id: number,
  changes: Partial<components["schemas"]["Point"]> = {},
): components["schemas"]["Point"] {
  const agent = {
    id: "reader",
    type: "reader",
    run_id: "first",
    place: 1,
    thread_id: "fees",
    thread: "thread fees",
  };
  return {
    id,
    level: "agent",
    project_id: "parking",
    thread_id: "fees",
    agent,
    kind: "fact",
    text: `point ${id.toString()}`,
    line: "",
    reason: "",
    evidence: [],
    state: "in_use",
    outcome: null,
    outcome_reason: "",
    found_by: agent,
    made_from: null,
    corrects: null,
    replaced_by: null,
    above: null,
    taken_in_as: null,
    pinned: false,
    characters: null,
    work_missing: null,
    for_person: false,
    question: null,
    against: null,
    against_instructions: false,
    original_removed: false,
    took_place_of: [],
    created_at: "2026-01-02T03:04:05Z",
    steps: [
      {
        decision: `decision ${id.toString()}`,
        what: "marked",
        by: "agent",
        by_user: null,
        agent,
        run_id: "first",
        reason: "",
        words_before: null,
        time: "2026-01-02T03:04:05Z",
      },
    ],
    ...changes,
  };
}

/** A page of the memory of a project. Without counts of its own it counts its points. */
export function aPointPage(points: Point[], changes: Partial<PointPage> = {}): PointPage {
  const count = (field: "state" | "kind", value: string) =>
    points.filter((point) => point[field] === value).length;
  return {
    points,
    older: false,
    pinned_characters: 0,
    by_state: {
      in_use: count("state", "in_use"),
      offered: count("state", "offered"),
      out_of_date: count("state", "out_of_date"),
      left_out: count("state", "left_out"),
      blocked: count("state", "blocked"),
    },
    by_kind: {
      decision: count("kind", "decision"),
      fact: count("kind", "fact"),
      convention: count("kind", "convention"),
      warning: count("kind", "warning"),
      question: count("kind", "question"),
      finding: count("kind", "finding"),
    },
    ...changes,
  };
}

/** A skill that every engineer may use, and that no agent has loaded yet. */
export function aSkill(name: string, changes: Partial<Skill> = {}): Skill {
  return {
    name,
    description: `Does ${name} well.`,
    compatibility: null,
    programs: [],
    python_packages: [],
    files: 1,
    size: 2_000,
    types: ["engineer"],
    newest_load: null,
    ...changes,
  };
}

/** The skills of a server, with nothing wrong unless a test says otherwise. */
export function aSkillList(skills: Skill[], changes: Partial<SkillList> = {}): SkillList {
  return { skills, refused: [], missing: [], ...changes };
}

/** What a clearing would remove. It names its points by how many they are. */
export function aClearing(points: number, changes: Partial<Clearing> = {}): Clearing {
  return {
    points,
    size: points * 1_000,
    lose_original: 0,
    seen: `these ${String(points)}`,
    ...changes,
  };
}

/** The archive of a memory, of which nothing can go unless a test says otherwise. */
export function anArchive(changes: Partial<MemoryArchive> = {}): MemoryArchive {
  return {
    points: 0,
    size: 0,
    limit: 10_000_000,
    full: false,
    unreferenced: aClearing(0),
    with_originals: aClearing(0),
    ...changes,
  };
}

/** Points of one thread on which a person decides, or one that the coordinator asks about. */
export function aPointQuestion(
  points: OpenPoint[],
  changes: Partial<PointQuestion> = {},
): PointQuestion {
  return {
    project_id: "parking",
    project: "parking",
    thread_id: "fees",
    thread: "thread fees",
    question: null,
    instructions: null,
    points,
    since: "2026-01-02T03:04:05Z",
    ...changes,
  };
}

/** A line that is held while a run waits in it. */
export function aHeldLine(threadId: string, changes: Partial<HeldLine> = {}): HeldLine {
  return {
    thread_id: threadId,
    thread: `thread ${threadId}`,
    kind: "work",
    project_id: "parking",
    project: "parking",
    held_by: `run of ${threadId}`,
    place: 1,
    state: "failed",
    held_for: "failure",
    in_line: 1,
    since: "2026-01-02T03:04:05Z",
    ...changes,
  };
}

/** A result that the coordinator checked. Its work goes to the Git server of its project. */
export function aCheckedResult(
  threadId: string,
  changes: Partial<ResultToConfirm> = {},
): ResultToConfirm {
  return {
    thread_id: threadId,
    thread: `thread ${threadId}`,
    project_id: "parking",
    project: "parking",
    result_state: "to_confirm",
    reason: null,
    said: null,
    checked_in: "console-1",
    moves_work: true,
    git_server: "forgejo",
    since: "2026-01-02T03:04:05Z",
    ...changes,
  };
}

/** A result that did not get to the Git server of its project. */
export function aMissingResult(
  threadId: string,
  changes: Partial<ResultNotThere> = {},
): ResultNotThere {
  return {
    thread_id: threadId,
    thread: `thread ${threadId}`,
    project_id: "parking",
    project: "parking",
    result_state: "not_requested",
    reason: "no_request",
    said: null,
    checked_in: null,
    moves_work: true,
    git_server: "forgejo",
    since: "2026-01-02T03:04:05Z",
    ...changes,
  };
}

export function aThread(id: string, changes: Partial<Thread> = {}): Thread {
  return {
    id,
    project_id: "parking",
    title: `thread ${id}`,
    short: id,
    kind: "work",
    opened_by: "person",
    state: "open",
    held_by: null,
    held_for: null,
    branch: null,
    result: null,
    taken_before: null,
    opened_at: "2026-01-02T03:04:05Z",
    opened_by_user: null,
    closed_by_user: null,
    ...changes,
  };
}

/** A thread as a page of threads gives it, with how it stands. */
export function aThreadInPage(
  id: string,
  changes: Partial<ThreadInPage> = {},
): ThreadInPage {
  return {
    ...aThread(id),
    standing: "new",
    runs: 0,
    in_line: 0,
    working: false,
    last_run: null,
    questions_waiting: 0,
    commands_waiting: 0,
    pauses_waiting: 0,
    work_branch: null,
    ...changes,
  };
}

/** A page of threads. Without counts of its own every thread on it is open. */
export function aThreadPage(
  threads: ThreadInPage[],
  changes: Partial<ThreadPage> = {},
): ThreadPage {
  const every = threads.length;
  return {
    threads,
    older: false,
    by_state: { every, open: every, closed: 0, working: 0, waiting: 0, outside: 0 },
    by_opener: { every, person: every, coordinator: 0 },
    ...changes,
  };
}

/** A run of a thread of the project parking. */
export function aRunOf(
  thread: string,
  place: number,
  changes: Partial<RunOfThread> = {},
): RunOfThread {
  return {
    ...aRun(`${thread}-${String(place)}`),
    thread_id: thread,
    place,
    thread: `thread ${thread}`,
    project_id: "parking",
    project: "parking",
    answer: null,
    failure: null,
    messages_not_taken: [],
    notices: [],
    files: [],
    began: true,
    summary: null,
    folds_to: null,
    conversation: null,
    keep: null,
    attachments: [],
    ...changes,
  };
}

export function anAgent(
  id: string,
  parent: string | null,
  changes: Partial<Agent> = {},
): Agent {
  return {
    id,
    parent_id: parent,
    type: "reader",
    model: "default",
    task: "Read it.",
    state: "working",
    turn: 1,
    input_tokens: 12,
    output_tokens: 34,
    pause_reason: null,
    paused_since: null,
    goes_on_at: null,
    went_on_by_user: null,
    question: null,
    commands: [],
    messages: [],
    working_copy: null,
    branch: null,
    context_tokens: null,
    context_window: null,
    compacts_at: null,
    compaction_wish: null,
    created_at: "2026-01-02T03:04:05Z",
    ...changes,
  };
}

/** An agent whose model gives no answer. The server lets it go on after ten minutes. */
export function aPausedAgent(
  id: string,
  parent: string | null,
  changes: Partial<Agent> = {},
): Agent {
  return anAgent(id, parent, {
    state: "paused",
    pause_reason: "provider_away",
    paused_since: "2026-01-02T03:14:05Z",
    goes_on_at: "2026-01-02T03:24:35Z",
    ...changes,
  });
}

/** The settings for all projects as a server gives them before anybody changed one. */
export function someSettings(changes: Partial<KeptSettings> = {}): KeptSettings {
  return {
    writing_rules: "",
    answer_language: "",
    new_project: {
      results: "auto",
      questions: "auto",
      memory: "auto",
      pinned_size: 4000,
      thread_points_size: 2000,
      directory_size: 2000,
      archive_size: 10_000_000,
      skills: "all",
      coordinator_model: null,
      notices: true,
      threads_at_work: 3,
      lasting_branches: false,
    },
    by_user: null,
    changed_at: null,
    ...changes,
  };
}

/** A chat as a list gives it. */
export function aChat(id: string, changes: Partial<ChatInList> = {}): ChatInList {
  const at = "2026-01-02T03:04:05Z";
  return { id, title: `chat ${id}`, last_text_at: at, opened_by_user: null, ...changes };
}

/** A page of chats. Without counts of its own every chat on it is of today. */
export function aChatPage(chats: ChatInList[], changes: Partial<ChatPage> = {}): ChatPage {
  const every = chats.length;
  return {
    chats,
    older: false,
    by_whose: { own: every, shared: 0 },
    by_age: { every, today: every, week: every, older: 0 },
    ...changes,
  };
}
