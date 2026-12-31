// The forms of what the server is to give for the settings for all projects and the
// files at a text. The description of the API does not hold them yet. The pages
// are built on these forms first. When the description holds them, the types come from
// schema.ts as the others do, and this file goes.

import type {
  AgentType,
  ChatRead,
  Configuration,
  Mode,
  RunOfThread,
} from "./types";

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
 * console. The description knows a chat. It does not know the files of a text yet.
 */
export type Chat = Omit<ChatRead, "runs"> & { runs: ChatRun[] };

/** A type says whether its agents talk to a person. The server does not hand that out yet. */
export type AgentTypeRead = AgentType & { talks_to_person?: boolean };

/** What the server read from its files, with what a type says beyond the contract. */
export type ConfigRead = Omit<Configuration, "agent_types"> & {
  agent_types: AgentTypeRead[];
};
