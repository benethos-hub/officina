// What was taken of a thread before somebody opened it again, in words without Git.

import type { ResultOfThread, RunOfThread, Thread } from "../api/types";

type Before = Pick<Thread, "taken_before">;

/** The place of the last run that an earlier result of a thread counts for, or 0. */
export function takenUpTo({ taken_before: before }: Before): number {
  return before?.counts_to ?? 0;
}

/** The runs that such a result does not count for. Without one these are all runs. */
export function runsSince<Run extends Pick<RunOfThread, "place">>(
  thread: Before,
  runs: Run[],
): Run[] {
  const upTo = takenUpTo(thread);
  return runs.filter((run) => run.place > upTo);
}

/** Say whether an earlier result has come into the start or to the Git server. */
export function isWhereItBelongs({ taken_before: before }: Before): boolean {
  const state = before?.state;
  return state === "brought_in" || state === "requested" || state === "pushed";
}

const WHERE: Partial<Record<ResultOfThread["state"], string>> = {
  brought_in: "The start of the project holds that work.",
  requested: "A request to merge was made for that work at the Git server.",
  pushed: "The branch of the thread was pushed to the Git server with that work.",
  // No other one of this state stays taken.
  not_requested: "The Git server had a request to merge for that work already.",
  nothing: "The thread had changed nothing by then.",
  not_asked: "That work stayed on the branch of the thread.",
};

/** What became of an earlier result, in a project with a repository. */
export function whereItWent({ state }: Pick<ResultOfThread, "state">): string {
  return WHERE[state] ?? "";
}

/** What a request from before does once further work of the thread is pushed. */
export function onRequestOfBefore({ taken_before: before }: Before): string {
  switch (before?.state) {
    case "requested":
      return " When the earlier request is still open, it shows this work then.";
    case "pushed":
      return " When a request for this branch is open there, it shows this work then.";
    default:
      return "";
  }
}
