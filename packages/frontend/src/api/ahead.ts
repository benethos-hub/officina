// The forms of what the server is to give for the settings for all projects, the chats
// and the files at a text. The description of the API does not hold them yet. The pages
// are built on these forms first. When the description holds them, the types come from
// schema.ts as the others do, and this file goes.

import type { RunOfThread, Thread } from "./types";

/** The two texts that hold for all projects. */
export interface Settings {
  /** Every agent gets them. */
  writing_rules: string;
  /** Only an agent that a person talks to gets it. */
  answer_language: string;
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
