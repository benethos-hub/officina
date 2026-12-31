// The forms of what the server is to give for the files at a text and for a fold that a
// person asked for. The description of the API does not hold them yet. The pages are
// built on these forms first. When the description holds them, the types come from
// schema.ts as the others do, and this file goes.

import type { ChatRead, RunOfThread } from "./types";

/**
 * A run of a console that sums up its older runs says what a person asked it to keep. A
 * server that folds on a wish names `keep` with every run, and null where there is none.
 */
export type RunWithKeep = RunOfThread & { keep?: string | null };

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
