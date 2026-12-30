// The forms of what the server is to give for the settings for all projects, its own
// state, the chats and the files at a text. The description of the API does not hold them yet. The pages
// are built on these forms first. When the description holds them, the types come from
// schema.ts as the others do, and this file goes.

import type { Found, Mode, RunOfThread, Thread } from "./types";

/** The values with which the form of a new project begins, named as a project names them. */
export interface ValuesOfNewProject {
  results: Mode;
  questions: Mode;
  memory: Mode;
  pinned_size: number;
  thread_points_size: number;
  archive_size: number;
  skills: "all" | string[];
  coordinator_model: string | null;
  notices: boolean;
  threads_at_work: number;
  lasting_branches: boolean;
}

/** What holds for all projects: two texts and the values of a new project. */
export interface Settings {
  /** Every agent gets them. */
  writing_rules: string;
  /** Only an agent that a person talks to gets it. */
  answer_language: string;
  /** A server that has the two texts alone leaves them out. */
  new_project?: ValuesOfNewProject;
}

/** A chat in a list. */
export interface ChatInList {
  id: string;
  title: string;
  /** When its newest text came. */
  last_text_at: string;
}

/** The filters of the chats by the time of the newest text. */
export type ChatAge = "today" | "week" | "older";

/**
 * One page of chats, the one with the newest text first, and how many each filter
 * would show.
 */
export interface ChatPage {
  chats: ChatInList[];
  /** Whether the server has others behind these. */
  older: boolean;
  by_age: Record<"every" | ChatAge, number>;
}

/** A file that the server took and that waits for its text. */
export interface FileTaken {
  id: string;
}

/** A file that went with a text, as the text says it when it is read. */
export interface FileOfText {
  /** The server hands its content out under this id. */
  id: string;
  name: string;
  version: number;
  kind: string;
  size: number;
  /** The name that it had in its chat, when the project gave it another one. */
  named_before?: string | null;
}

/** A run of a chat. Its task is the text of a person, and it names the files of the text. */
export type ChatRun = RunOfThread & { attachments?: FileOfText[] };

/**
 * One chat with the line of its runs, the oldest first. Each text of a person is a run.
 * A run that folds the older part of the talk names the last run that it folds, as in a
 * console.
 */
export interface Chat {
  id: string;
  title: string;
  opened_at: string;
  runs: ChatRun[];
}

/**
 * Where a chat goes on: a project that is there, or a new one with its name and the
 * choice whether the system makes a repository for it.
 */
export type MoveOfChat =
  | { project_id: string }
  | { new_project: { name: string; makes_repository: boolean } };

/** A thread that began as a chat says after which run it was taken into its project. */
export type ThreadFromChat = Thread & {
  from_chat?: { after_run: number; moved_at: string } | null;
};

/** What a worker can do, as it says it in its sign. */
export type Ability = "search" | "commands" | "disk" | "repository" | "folder";

/** A worker that gave a sign of late. It has no name, since that would name a machine. */
export interface WorkerSeen {
  id: string;
  can: Ability[];
  /** The logical names of its models. */
  models: string[];
  first_seen_at: string;
  last_seen_at: string;
}

/** Something that a project or a type needs and no worker has. */
export interface Missing {
  ability: Ability | "model";
  /** The logical name of the model, or the name of the repository or the folder. */
  name: string | null;
  /** The types of agents that need it. */
  types: string[];
  projects: { id: string; name: string }[];
}

/** How the server stands, and the workers that it heard of. */
export interface StateOfServer {
  started_at: string;
  /** The revision of the database. It differs from the newest one before a migration. */
  database_revision: string | null;
  newest_revision: string;
  nats_answers: boolean;
  /** Null while NATS does not answer. */
  tasks_waiting: number | null;
  tasks_at_work: number | null;
  workers: WorkerSeen[];
  /** Null right after a start, while a worker may not have been heard yet. */
  missing: Missing[] | null;
}

/** A type of agents as the server read it from its file. */
export interface AgentTypeRead {
  name: string;
  description: string;
  model: string;
  effort?: string | null;
  tools?: string[];
  spawns?: string[];
  workplace?: string | null;
  keeps_work?: boolean;
  network?: boolean;
  remote?: boolean;
  checks?: string | null;
  memory?: string | null;
  skills?: string[];
  talks_to_person?: boolean;
  instructions: string;
}

export interface WorkflowRead {
  name: string;
  description: string;
  lead?: string | null;
  reviewer?: string | null;
  instructions: string;
}

/** A check for commands: what runs at once, what never runs, and who judges the rest. */
export interface CheckRead {
  name: string;
  description: string;
  allow?: string[];
  refuse?: string[];
  judge?: string | null;
  /** A person is asked when the judge is unsure. */
  person?: boolean;
  instructions: string;
}

/** The files of the folder with the configuration, as the server read them at its start. */
export interface ConfigRead {
  agent_types: AgentTypeRead[];
  workflows: WorkflowRead[];
  checks: CheckRead[];
}

/** What a search found, with the chats whose titles fit. A server without chats names none. */
export type FoundWithChats = Found & {
  chats?: { hits: Pick<ChatInList, "id" | "title">[]; more: boolean };
};
