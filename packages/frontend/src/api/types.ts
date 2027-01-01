// The types of the server under short names. The file schema.ts is
// generated from the OpenAPI description of the server.

import type { components } from "./schema";

type Schemas = components["schemas"];

/** A project to enter. The server fills in what is left out. */
export type NewProject = Pick<Schemas["NewProject"], "name"> &
  Partial<Schemas["NewProject"]>;
/**
 * A project. The page can be newer than the server. A server that
 * knows no archive leaves the time of the archive out. One that keeps
 * every file itself leaves out where the files lie, and one that knows
 * no folders, no links or no skills leaves them out. One that makes no
 * request to merge leaves out what runs at the remote.
 */
export type Project = Omit<Schemas["Project"], Later> &
  Partial<Pick<Schemas["Project"], Later>>;
type Later =
  | "archived_at"
  | "files_at"
  | "folders"
  | "git_server"
  | "links"
  | "moves_start"
  | "skills"
  | OfMemory;
/** How the memory of a project is kept. A server of an earlier version has none. */
type OfMemory =
  "memory" | "pinned_size" | "thread_points_size" | "directory_size" | "archive_size";
/** A page that a person names for the agents of a project. */
export type ProjectLink = Schemas["ProjectLink"];
/**
 * One version of a file of a project. A server of an earlier version does not say that the
 * coordinator saved it, whether it is an attachment or a result, nor of what it is a copy.
 */
export type ProjectFile = Omit<Schemas["ProjectFile"], LaterInFile> &
  Partial<Pick<Schemas["ProjectFile"], LaterInFile>>;
type LaterInFile = "by_coordinator" | "belongs_to" | "copy_of";
/** Where a file belongs: to what a person gave the project or to what agents made. */
export type FileSide = Schemas["FileSide"];
/** Some files of one side, how many there are, and how many each group would show. */
export type FilePage = Omit<Schemas["FilePage"], "files"> & { files: ProjectFile[] };
/** What a file is for a person who looks for it. */
export type FileGroup = Schemas["FileGroup"];
export type FileOrder = Schemas["FileOrder"];
/** Where the files of a project lie. */
export type FilePlace = Schemas["FilePlace"];
/** The projects with how each one stands, and how many each filter would show. */
export type ProjectList = Omit<Schemas["ProjectList"], "projects"> & {
  projects: ProjectInList[];
};
/** The products at a remote that the server knows. */
export type GitServer = Schemas["GitServer"];
/**
 * A server of an earlier version counts no held lines, no pauses and no results that did
 * not arrive, and it has no memory.
 */
export type ProjectInList = Omit<Schemas["ProjectInList"], LaterInList> &
  Partial<Pick<Schemas["ProjectInList"], LaterInList>>;
type LaterInList =
  | "lines_waiting"
  | "results_waiting"
  | "pauses_waiting"
  | "points_waiting"
  | "archive_full"
  | "git_server"
  | "skills"
  | OfMemory;
/** What the small search found, in groups. */
export type Found = Schemas["Found"];
/** A chat in a list, with the time of its newest text. */
export type ChatInList = Schemas["ChatInList"];
/** The filters of the chats by the time of the newest text. */
export type ChatAge = Schemas["ChatAge"];
/** One page of chats, and how many each filter would show. */
export type ChatPage = Schemas["ChatPage"];
/**
 * One chat with the line of its runs, the oldest first. Each text of a person is a run,
 * and the run names the files that went with the text.
 */
export type Chat = Omit<Schemas["Chat"], "runs"> & { runs: RunOfThread[] };
/** A file that the server took and that waits for its text. */
export type FileTaken = Schemas["FileTaken"];
/** A file that went with a text. The server hands its content out under its id. */
export type FileOfText = Schemas["FileOfText"];
/** Where a chat goes on: a project that is there, or a new one. It names one of them. */
export type MoveOfChat = Schemas["MoveOfChat"];
/** What changes in a project. The rest stays as it is. */
export type NewCredential = Pick<Schemas["NewCredential"], "secret"> &
  Partial<Schemas["NewCredential"]>;
export type ProjectChange = Partial<Schemas["ProjectChange"]>;
/** Who decides on a matter of a project. */
export type Mode = Schemas["Mode"];
export type MemoryMode = Schemas["MemoryMode"];
/** What the server told a console. One of an earlier version leaves the files out. */
export type Notice = Omit<Schemas["Notice"], "files"> & { files?: ProjectFile[] };
/** The page can be newer than the server. What a server left out counts as null. */
export type Run = Omit<Schemas["Run"], "purpose"> &
  Partial<Pick<Schemas["Run"], "purpose">>;
export type RunOfThread = Omit<Schemas["RunOfThread"], New | "files" | "notices"> &
  Partial<Pick<Schemas["RunOfThread"], New>> & {
    files?: ProjectFile[];
    notices: Notice[];
  };
type New =
  "summary" | "folds_to" | "conversation" | "keep" | "purpose" | "attachments";
export type Failure = Schemas["Failure"];
export type RunState = Schemas["RunState"];
/** What a server leaves out that is older than the page counts as null. */
export type Agent = Omit<Schemas["Agent"], Context> &
  Partial<Pick<Schemas["Agent"], Context>>;
type Context =
  "context_tokens" | "context_window" | "compacts_at" | "compaction_wish";
export type Event = Schemas["Event"];
export type Text = Schemas["Text"];
/** A server of an earlier version says nothing on the result of a thread. */
export type Thread = Omit<Schemas["Thread"], "result"> &
  Partial<Pick<Schemas["Thread"], "result">>;
/** What became of the result of a closed thread. */
export type ResultOfThread = Schemas["ResultOfThread"];
/** One page of the threads of a project, with how many each filter would show. */
export type ThreadPage = Omit<Schemas["ThreadPage"], "threads"> & {
  threads: ThreadInPage[];
};
/** A thread in a page of the list, with how it stands. */
export type ThreadInPage = Omit<Schemas["ThreadInPage"], "result" | "pauses_waiting"> &
  Partial<Pick<Schemas["ThreadInPage"], "result" | "pauses_waiting">>;
export type ThreadStanding = Schemas["ThreadStanding"];
/** A question or a command of an agent. */
export type WaitingForPerson = Schemas["WaitingForPerson"];
/** A thread or a console whose line is held while runs wait in it. */
export type HeldLine = Schemas["HeldLine"];
/** An agent that is paused until a person puts the reason in order. */
export type PausedForPerson = Schemas["PausedForPerson"];
export type PauseReason = PausedForPerson["pause_reason"];
/** A result that the coordinator checked. A person confirms it. */
export type ResultToConfirm = Omit<Schemas["WaitingResult"], "result_state" | "checked_in"> & {
  result_state: "to_confirm";
  /** The run of the console in which it was checked. */
  checked_in: string;
};
/** A result that somebody took and that did not arrive where its project wants it. */
export type ResultNotThere = Omit<Schemas["WaitingResult"], "result_state"> & {
  result_state: ResultOfThread["state"];
};
/** The result of a thread on which a person decides. */
export type WaitingResult = ResultToConfirm | ResultNotThere;
/**
 * A point of the memory with everything that was done with it. A server of an earlier
 * version does not say whose place it took.
 */
export type Point = Omit<Schemas["Point"], "took_place_of"> &
  Partial<Pick<Schemas["Point"], "took_place_of">>;
/** One thing that was done with a point. */
export type PointStep = Schemas["PointStep"];
/** One page of the points of a project, with how many each filter would show. */
export type PointPage = Omit<Schemas["PointPage"], "points"> & { points: Point[] };
/**
 * A point with those that it was made from, the nearest first. Its `entries` are those
 * that lose their place when a person puts it to use. A server of an earlier version
 * leaves them out.
 */
export type PointWithOriginals = Point & { originals: Point[]; entries?: Point[] };
/**
 * What a person decides on together: one point that the coordinator is unsure about, or
 * all points of a thread that wait for a person.
 */
export type PointQuestion = Omit<Schemas["PointQuestion"], "points"> & {
  points: OpenPoint[];
};
/**
 * A point that waits for a person. Its `entries` are those whose place it takes. One of
 * them can be an offer on which nobody decided yet. When nothing loses its place, they are
 * what the point speaks of.
 */
export type OpenPoint = Point & { entries: Point[] };
export type PointDecision = Pick<Schemas["PointDecision"], "answer"> &
  Partial<Schemas["PointDecision"]>;
/** What the memory of a project keeps below its entries, and what could be removed. */
export type MemoryArchive = Schemas["MemoryArchive"];
/** What a clearing of the archive would remove. */
export type Clearing = Schemas["Clearing"];
/** The skills of the server, and the folders and names that lead to none. */
export type SkillList = Schemas["SkillList"];
export type Skill = Schemas["Skill"];
/** How it went when an agent loaded a skill. */
export type SkillLoad = Schemas["SkillLoad"];
/** What a person writes into the memory of a project. */
export type NewEntry = Pick<Schemas["NewEntry"], "kind" | "text"> &
  Partial<Schemas["NewEntry"]>;
/** What changes in an entry. The rest stays as it is. */
export type EntryChange = Partial<Schemas["EntryChange"]>;

/** A user at something that was done. The name is null once the user is removed. */
export type NamedUser = Schemas["NamedUser"];

/** What holds for every project: two texts for the agents, and what a new project begins with. */
export type SettingsForAll = Schemas["SettingsForAll"];
/** The same with who changed them last. A page reads this and never sends it. */
export type KeptSettings = Schemas["KeptSettings"];
/** The values with which the form of a new project begins, named as a project names them. */
export type ProjectDefaults = Schemas["ProjectDefaults"];
/** How the server stands, and the workers that it heard of. */
export type ServerState = Schemas["ServerState"];
/** A worker that gave a sign of late. It has no name, since that would name a machine. */
export type SeenWorker = Schemas["SeenWorker"];
/** What a worker can do beside running agents, and `model` for a model that it has. */
export type Ability = Schemas["Ability"];
/** Something that a project or a type needs and no worker has. */
export type Missing = Schemas["Missing"];
/** A type of agents as the server read it from its file. */
export type AgentType = Schemas["AgentType"];
/** A text that agents of several types get, with the types that get it. */
export type SharedPart = Schemas["SharedPart"];
export type Workflow = Schemas["Workflow"];
/** A check for commands: what runs at once, what never runs, and who judges the rest. */
export type Check = Schemas["Check"];
/** The files of the folder with the configuration, as the server read them at its start. */
export type Configuration = Schemas["Configuration"];

/** Sent by the live connection of a run alone, which OpenAPI does not describe. */
export interface AgentChanged {
  kind: "agent_changed";
  agent: Agent;
}

/** How far an answer of a model is. Sent by the live connection of the lists alone. */
export interface RequestAtWork {
  kind: "request_at_work";
  run_id: string;
  agent_id: string;
  /** Null once the request is over. */
  phase: "waits" | "thinks" | "writes" | "calls" | null;
  /** Since the request was sent. */
  seconds: number;
  /** An estimate of what the answer has so far. */
  tokens: number;
}

/** Something in the lists is new or changed. Sent by a live connection alone. */
export interface Change {
  what: "run" | "thread" | "project" | "waiting" | "memory";
  run_id: string | null;
  thread_id: string | null;
  project_id: string | null;
}
