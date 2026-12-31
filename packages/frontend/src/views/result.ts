// What became of the result of a thread, in words without Git.

import type { Project, ResultOfThread, RunOfThread, Thread } from "../api/types";
import type { Look } from "../blocks/Chip";

type State = ResultOfThread["state"];
type Reason = NonNullable<ResultOfThread["reason"]>;
/** What the words follow from. */
type Ended = Pick<Thread, "state" | "result"> & {
  /** A run of the thread left work. */
  left: boolean;
};

/**
 * The runs in which the work of a thread was done. The server enters others, in
 * which agents bring the result together with the start of the project.
 */
export function ownRuns(runs: RunOfThread[]): RunOfThread[] {
  return runs.filter((run) => run.purpose == null);
}

/** Say whether a run of the thread left work. The server goes by the same rule. */
export function leftWork(runs: RunOfThread[]): boolean {
  return ownRuns(runs).some((run) => run.state === "finished" && run.commit !== null);
}

const ENDED = new Set<RunOfThread["state"]>(["finished", "failed", "stopped"]);

/** Say whether a run of the thread works or waits, so that its result is not final. */
export function isAtWork(runs: Pick<RunOfThread, "state">[]): boolean {
  return runs.some((run) => !ENDED.has(run.state));
}

/**
 * Say whether a taken result moves the start of new threads in a project.
 *
 * With a remote the threads start at the branch there. Nothing is pushed to it,
 * so nothing moves.
 */
export function movesStart(project: Project): boolean {
  return (
    project.repository !== null &&
    project.moves_start === true &&
    (project.remote ?? "") === ""
  );
}

/** Why nothing moves in a project, for a person who takes a result there. */
export function whyNothingMoves(project: Project): string {
  if (project.repository === null) {
    return "This project has no repository, so nothing is moved.";
  }
  if ((project.remote ?? "") !== "") {
    return "The threads of this project start at its remote. Nothing is pushed there, so nothing is moved. The work stays on the branch of the thread.";
  }
  return "This project moves nothing. The work stays on the branch of the thread.";
}

interface Words {
  look: Look;
  /** A few words, as in a chip. */
  short: string;
  /** What it means for the work. */
  long: string;
}

const KEPT = "The work is kept on the branch of the thread.";
const FIRST = "Other work came into the start of the project first.";

/** Why a result stayed out. "Both" are that other work and the work of the thread. */
const WHY: Record<Reason, string> = {
  no_agent: "This server has no agent that brings both together.",
  not_finished: "An agent that was to bring both together, or to check that, did not finish.",
  gave_up: "An agent could not bring both together.",
  tests_failed: "An agent brought both together. After that a test failed.",
  work_missing: "An agent brought both together. After that some work of this thread was missing.",
  refused: "An agent brought both together. A second one checked it and found something wrong.",
  unsure:
    "An agent brought both together. A second one checked it and could not say whether it is right.",
  moved_again: "Each time an agent had brought both together, more work had come in.",
  no_request: "The Git server shows no request to merge for this result.",
  not_pushed: "The branch at the Git server does not hold this result.",
  remote_silent: "The Git server did not answer.",
  made_before: "The Git server had a request to merge for this result already. No new one was made.",
  confirmed_before:
    "The result was taken before the project named this Git server, so it was not pushed there.",
  target_refused:
    "The branch to merge into has a name that is not used in a command. The settings of the project can name another one.",
};

const WORDS: Record<Exclude<State, "not_asked" | "beside">, Words> = {
  waiting: {
    look: "run",
    short: "being brought in",
    long: "A worker brings the result into the start of the project.",
  },
  joining: {
    look: "run",
    short: "being brought together",
    long: `${FIRST} An agent brings both together. Nobody has to do anything.`,
  },
  brought_in: {
    look: "ok",
    short: "brought in",
    long: "The start of the project holds this work. New threads start with it.",
  },
  in_use: {
    look: "wait",
    short: "start in use",
    long: `Someone works in the folder of the repository, and bringing the result in would write over that. Nothing was changed. ${KEPT}`,
  },
  nothing: {
    look: "idle",
    short: "no work",
    long: "The thread changed nothing, so there is nothing to bring in.",
  },
  failed: {
    look: "bad",
    short: "not brought in",
    long: `A worker tried three times and could not bring the result in. ${KEPT}`,
  },
  requesting: {
    look: "run",
    short: "being pushed",
    long: "An agent pushes the result to the Git server and makes a request to merge there.",
  },
  requested: {
    look: "ok",
    short: "request made",
    long: "A request to merge was made at the Git server. What became of it stands there.",
  },
  pushed: {
    look: "ok",
    short: "pushed",
    long: "The branch of the thread was pushed to the Git server. A person makes the request to merge there.",
  },
  not_requested: {
    look: "wait",
    short: "no request",
    long: `No request to merge was made at the Git server. ${KEPT}`,
  },
};

/** The words for a thread that was closed before the server kept results. */
const NOT_KNOWN: Words = {
  look: "idle",
  short: "not known",
  long: "The thread was closed before the server kept what became of a result. The start of the project may hold its work or not.",
};

/**
 * The words for the result of a thread, or null where there is nothing to say. An
 * open thread has a result only when it stayed out. A server of an earlier version
 * leaves the result out.
 */
export function wordsOf({ state, result, left }: Ended, project: Project): Words | null {
  // A project without a repository has no start that could hold the work.
  if (project.repository === null || result === undefined) return null;
  if (result === null) {
    return state === "closed" && left && movesStart(project) ? NOT_KNOWN : null;
  }
  if (result.state === "beside") {
    const why =
      result.reason == null
        ? "This result does not build on it, so it was not brought in."
        : WHY[result.reason];
    return { look: "wait", short: "not brought in", long: `${FIRST} ${why} ${KEPT}` };
  }
  if (result.state !== "not_asked") return WORDS[result.state];
  if (!left) return WORDS.nothing;
  if (movesStart(project) && result.confirmed_by_user != null) {
    // The project had a remote then, or moved nothing. Now it would.
    return {
      look: "idle",
      short: "on its branch",
      long: `The result was taken while this project brought none in. New threads do not start with it. ${KEPT}`,
    };
  }
  if (movesStart(project)) {
    return {
      look: "idle",
      short: "not taken",
      long: `Nobody took the result. New threads do not start with it. ${KEPT}`,
    };
  }
  return { look: "idle", short: "on its branch", long: whyNothingMoves(project) };
}

/** A way to bring in what the start of a project lacks: the button and what follows. */
interface Way {
  button: string;
  follows?: string;
}

/** What a person can do about the result of a thread, or null where nothing is left. */
export function wayIn({ state, result, left }: Ended, project: Project): Way | null {
  if (!movesStart(project) || project.archived_at != null) return null;
  if (!left || result === undefined) return null;
  if (result === null) {
    if (state !== "closed") return null;
    return {
      button: "Take the result",
      follows: "The work comes into the start of the project, unless it is there already.",
    };
  }
  switch (result.state) {
    case "not_asked":
      return {
        button: result.confirmed_by_user == null ? "Take the result" : "Bring it in",
        follows: "The work comes into the start of the project.",
      };
    case "in_use":
    case "failed":
      return { button: "Ask again" };
    case "beside":
      if (state === "open") {
        return {
          button: "Ask again",
          follows:
            "The thread is open again. A new task can remove the reason. Asking again closes the thread, and agents try once more.",
        };
      }
      if (result.reason === "no_agent") {
        return {
          button: "Ask again",
          follows: "It helps once the server has such an agent.",
        };
      }
      return { button: "Ask again" };
    default:
      return null;
  }
}
