// What became of the result of a thread, in words without Git.

import type {
  GitServer,
  Project,
  ResultOfThread,
  ResultToConfirm,
  RunOfThread,
  Thread,
} from "../api/types";
import type { Look } from "../blocks/Chip";
import { GIT_SERVERS, requestsAt } from "./gitServer";
import { takenUpTo } from "./takenBefore";

type State = ResultOfThread["state"];
type Reason = NonNullable<ResultOfThread["reason"]>;
/** What the words follow from. */
type Ended = Pick<Thread, "state" | "result" | "taken_before"> & {
  /** A run of the thread left work that no earlier result counts for. */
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
 * With a remote the threads start at the branch there. A result goes to it as a request
 * to merge at most, so nothing moves.
 */
export function movesStart(project: Project): boolean {
  return (
    project.repository !== null &&
    project.moves_start === true &&
    (project.remote ?? "") === ""
  );
}

/** What follows at the Git server when a result is taken, or null where nothing does. */
export function whatIsRequested(project: Project): string | null {
  const at = requestsAt(project);
  return at === null ? null : whatFollowsAt(at);
}

function whatFollowsAt(at: GitServer): string {
  return at === "github"
    ? "The branch of the thread is pushed to GitHub. A person makes the request to merge there."
    : `The work is pushed to ${GIT_SERVERS[at]} with a request to merge.`;
}

/** Why nothing moves in a project, for a person who takes a result there. */
export function whyNothingMoves(project: Project): string {
  if (project.repository === null) {
    return "This project has no repository, so nothing is moved.";
  }
  if ((project.remote ?? "") !== "") {
    return "The threads of this project start at its remote. The project does not name what runs there, so no request to merge is made and nothing is pushed. The work stays on the branch of the thread.";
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
    "The result was taken before the project named this Git server, so nothing was sent there.",
  target_refused:
    "The branch to merge into has a name that the system does not use. The settings of the project can name another one as the branch that threads start at.",
};

/** Two reasons that say something else where a request was to be made. */
const WHY_NO_REQUEST: Partial<Record<Reason, string>> = {
  no_agent: "This server has no agent for that.",
  not_finished: "The agent that was to do it did not finish.",
};

const WORDS: Record<Exclude<State, "not_asked" | "beside" | "not_requested">, Words> = {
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
    long: "The result is on its way to the Git server.",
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
};

// Two states say something else where a request is to be made.

/** A result waits there until its work is stored. */
const BEING_STORED: Words = {
  look: "run",
  short: "being stored",
  long: "A worker stores the work of the thread. Then it goes to the Git server.",
};

/** One failed there only before the server was named. */
const FAILED_BEFORE: Words = {
  look: "bad",
  short: "no request",
  long: `A worker could not bring the result in before this project named its Git server. Nothing went there. ${KEPT}`,
};

const MISSING = ["beside", "in_use", "failed", "not_requested"] as const;

/** Say whether somebody took a result and it is not where it was to go. */
function isMissing(state: State): state is (typeof MISSING)[number] {
  return (MISSING as readonly State[]).includes(state);
}

/** What the words for such a result follow from. */
type Missing = Pick<ResultOfThread, "state" | "reason">;

/**
 * The words for a result that did not arrive. `at` is the Git server that it goes to, or
 * null where it comes into the start of the project.
 */
export function wordsOfMissing({ state, reason }: Missing, at: GitServer | null): Words {
  switch (state) {
    case "not_requested":
      return notRequested(reason ?? null, at);
    case "beside": {
      const why =
        reason == null
          ? "This result does not build on it, so it was not brought in."
          : WHY[reason];
      return { look: "wait", short: "not brought in", long: `${FIRST} ${why} ${KEPT}` };
    }
    case "in_use":
      return WORDS.in_use;
    default:
      return at === null ? WORDS.failed : FAILED_BEFORE;
  }
}

/** The words for a result that no request to merge was found for. */
function notRequested(reason: Reason | null, at: GitServer | null): Words {
  if (reason === "made_before") {
    return {
      look: "ok",
      short: "request there",
      long: "The Git server had a request to merge for this result already, so no new one was made. What became of it stands there.",
    };
  }
  // Nothing went wrong here. A person has to want it for this Git server.
  if (reason === "confirmed_before") {
    return { look: "idle", short: "on its branch", long: `${WHY[reason]} ${KEPT}` };
  }
  // One can have been made that nobody could look up.
  const known = reason !== "remote_silent";
  const missing = at === "github" ? "not pushed" : "no request";
  const why = reason === null ? "" : `${WHY_NO_REQUEST[reason] ?? WHY[reason]} `;
  return {
    look: "wait",
    short: known ? missing : "not known",
    long: known
      ? `The result did not go to the Git server as it should. ${why}${KEPT}`
      : `${why}So nobody knows whether the result is there. ${KEPT}`,
  };
}

/**
 * The words for a result that went nowhere, in a project that makes requests to merge. A
 * taken one is from before the project named its server, or a person left it there.
 */
function notAskedYet(taken: boolean): Words {
  if (taken) {
    return {
      look: "idle",
      short: "on its branch",
      long: "The result was taken and stays on the branch of the thread. It goes to the Git server when a person asks for that.",
    };
  }
  return {
    look: "idle",
    short: "not taken",
    long: `The thread was closed without taking its result, so it does not go to the Git server. A person can push the branch by hand. ${KEPT}`,
  };
}

/** The words for a thread that was closed before the server kept results. */
const NOT_KNOWN: Words = {
  look: "idle",
  short: "not known",
  long: "The thread was closed before the server kept what became of a result. The start of the project may hold its work or not.",
};

/** The words for a thread that goes on after its result was taken up to a run. */
function goesOnAfter(run: string): Words {
  return {
    look: "idle",
    short: `taken up to ${run}`,
    long: `The thread is open again. What comes after ${run} has to be taken anew.`,
  };
}

/** The words for a thread that was closed without what came after such a run. */
function notTakenAfter(run: string, left: boolean, project: Project): Words {
  if (!left) {
    return {
      look: "idle",
      short: `no work after ${run}`,
      long: `After ${run} the thread changed nothing in the repository.`,
    };
  }
  let follows = whyNothingMoves(project);
  if (whatIsRequested(project) !== null) {
    follows = `It does not go to the Git server. A person can push the branch by hand. ${KEPT}`;
  } else if (movesStart(project)) {
    follows = `New threads do not start with it. ${KEPT}`;
  }
  return {
    look: "idle",
    short: `not taken after ${run}`,
    long: `Nobody took what came after ${run}. ${follows}`,
  };
}

/**
 * The words for the result of a thread, or null where there is nothing to say. An
 * open thread has a result only when it stayed out. One that was opened again has the
 * result of before. A server of an earlier version leaves the result out.
 */
export function wordsOf(thread: Ended, project: Project): Words | null {
  const { state, result, left } = thread;
  // A project without a repository has no start that could hold the work.
  if (project.repository === null || result === undefined) return null;
  const upTo = takenUpTo(thread);
  const run = `run ${String(upTo)}`;
  if (result === null) {
    if (upTo > 0) return goesOnAfter(run);
    return state === "closed" && left && movesStart(project) ? NOT_KNOWN : null;
  }
  if (isMissing(result.state)) return wordsOfMissing(result, requestsAt(project));
  const requests = whatIsRequested(project);
  if (result.state === "requesting" && requests !== null) {
    return { ...WORDS.requesting, long: `${WORDS.requesting.long} ${requests}` };
  }
  if (result.state === "waiting" && requests !== null) return BEING_STORED;
  if (result.state !== "not_asked") return WORDS[result.state];
  if (upTo > 0 && !(left && result.taken)) return notTakenAfter(run, left, project);
  if (!left) return WORDS.nothing;
  if (requests !== null) return notAskedYet(result.taken);
  if (movesStart(project) && result.taken) {
    // The project had a remote then or moved nothing, or a person left it there.
    return {
      look: "idle",
      short: "on its branch",
      long: `The result was taken and not brought in. New threads do not start with it. ${KEPT}`,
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
  follows: string;
}

const TO_GIT_SERVER = "Take it to the Git server";
const INTO_THE_START = "The work comes into the start of the project.";

/**
 * The way to ask once more for a result that did not arrive. `at` is the Git server that it
 * goes to, or null where it comes into the start of the project.
 */
export function wayOnceMore({ state, reason }: Missing, at: GitServer | null): Way {
  if (at !== null) {
    // Nobody tried to push it yet in any other state.
    const again = state === "failed" || state === "not_requested";
    const button = again && reason !== "confirmed_before" ? "Try again" : TO_GIT_SERVER;
    return { button, follows: whatFollowsAt(at) };
  }
  if (state === "not_requested") return { button: "Bring it in", follows: INTO_THE_START };
  if (state === "beside" && reason === "no_agent") {
    return { button: "Ask again", follows: "It helps once the server has such an agent." };
  }
  return { button: "Ask again", follows: INTO_THE_START };
}

/** What follows when a person takes a result that the coordinator checked, or does not. */
export function onDeciding({ moves_work: moves, git_server: at }: ResultToConfirm): {
  take: string;
  close: string;
} {
  if (!moves) {
    return {
      take: "The result is confirmed. No work is moved.",
      close: "The result is not confirmed.",
    };
  }
  return {
    take: at === null ? `${INTO_THE_START} New threads then start with it.` : whatFollowsAt(at),
    close: "The work stays on the branch of the thread. New threads do not start with it.",
  };
}

/** What follows when a person leaves such a result on the branch of its thread. */
export function onLeaving(at: GitServer | null): string {
  return at === null
    ? "New threads do not start with it. The page of the thread can still bring it in."
    : "Nothing more goes to the Git server. The page of the thread can still send it.";
}

/** What follows when a person opens a closed thread again. */
export function onOpening({ result }: Pick<Thread, "result">, project: Project): string {
  const tasks = "It takes further tasks then. No run begins by itself.";
  if (result == null) return tasks;
  return hasArrived(result, project)
    ? `${tasks} What was taken stays taken. What comes after it has to be taken anew.`
    : `${tasks} The work so far becomes part of its next result.`;
}

/** Say whether a result was taken and has nowhere to go. The server has the same rule. */
function hasArrived(result: ResultOfThread, project: Project): boolean {
  if (!result.taken) return false;
  if (result.state === "not_asked") {
    return !movesStart(project) && requestsAt(project) === null;
  }
  return !isMissing(result.state) || result.reason === "made_before";
}

/**
 * The way to a request to merge, for the first time or once more. A result that nobody took
 * has none, since it would leave the system. One that has a request already needs none.
 */
function wayToGitServer(result: ResultOfThread | null, at: GitServer): Way | null {
  if (result === null || !result.taken || result.reason === "made_before") return null;
  if (isMissing(result.state)) return wayOnceMore(result, at);
  if (result.state !== "not_asked") return null;
  return { button: TO_GIT_SERVER, follows: whatFollowsAt(at) };
}

/** What a person can do about the result of a thread, or null where nothing is left. */
export function wayIn({ state, result, left }: Ended, project: Project): Way | null {
  if (project.archived_at != null || !left || result === undefined) return null;
  const at = requestsAt(project);
  if (at !== null) return wayToGitServer(result, at);
  if (!movesStart(project)) return null;
  if (result === null) {
    if (state !== "closed") return null;
    return {
      button: "Take the result",
      follows: "The work comes into the start of the project, unless it is there already.",
    };
  }
  if (result.state === "not_asked") {
    return { button: result.taken ? "Bring it in" : "Take the result", follows: INTO_THE_START };
  }
  if (!isMissing(result.state) || result.reason === "made_before") return null;
  if (state === "closed") return wayOnceMore(result, null);
  return {
    button: "Ask again",
    follows:
      "The thread is open again. A new task can remove the reason. Asking again closes the thread, and agents try once more.",
  };
}
