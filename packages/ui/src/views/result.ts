// What became of the result of a closed thread, in words without Git.

import type { Project, ResultOfThread } from "../api/types";
import type { Look } from "../blocks/Chip";

type State = ResultOfThread["state"];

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

const WORDS: Record<Exclude<State, "not_asked">, Words> = {
  waiting: {
    look: "run",
    short: "being brought in",
    long: "A worker brings the result into the start of the project.",
  },
  joining: {
    look: "run",
    short: "being brought together",
    long: `Other work came into the start of the project first. An agent brings both together. ${KEPT}`,
  },
  brought_in: {
    look: "ok",
    short: "brought in",
    long: "The start of the project holds this work. New threads start with it.",
  },
  beside: {
    look: "wait",
    short: "beside the start",
    long: `Other work came into the start of the project first. This result does not build on it, so it was not brought in. ${KEPT} An agent that brings such work together is being built.`,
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
};

/** The words for a result. A project that moves nothing reads `not_asked` otherwise. */
export function wordsOf(result: ResultOfThread, project: Project): Words {
  if (result.state !== "not_asked") return WORDS[result.state];
  if (movesStart(project)) {
    return {
      look: "idle",
      short: "not taken",
      long: `Nobody took the result. New threads do not start with it. ${KEPT}`,
    };
  }
  return { look: "idle", short: "on its branch", long: whyNothingMoves(project) };
}

/** Say whether a person can ask again to bring the result in. */
export function canAskAgain(result: ResultOfThread): boolean {
  return result.state === "in_use" || result.state === "failed";
}

/**
 * Say whether the start of the project lacks the work of a closed thread, so
 * that a person should not take it for done.
 */
export function isLeftOut(result: ResultOfThread | null | undefined, project: Project) {
  if (result == null) return false;
  if (result.state === "not_asked") return movesStart(project);
  return ["beside", "in_use", "failed"].includes(result.state);
}
