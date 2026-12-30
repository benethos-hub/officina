import type {
  HeldLine,
  Notice,
  Project,
  RunOfThread,
  Thread,
  WaitingForPerson,
} from "../api/types";

/** A notice can hold a part of a long question. This much is always there. */
const COMPARED = 1_000;

/**
 * Say who has the question of a thread. A person can answer it at any time.
 *
 * A command and a question of the coordinator itself are for the person alone. They
 * need no such word. `runs` are those of the console, in the order of its line.
 */
export function whoHas(
  one: WaitingForPerson,
  project: Project,
  console: Thread,
  runs: RunOfThread[],
): string | undefined {
  const { question } = one;
  if (question === null || one.thread_id === console.id) return undefined;
  const told = whenTold(
    runs,
    (notice) =>
      notice.reason === "asks" &&
      notice.run_id === one.run_id &&
      question.startsWith(notice.text.slice(0, COMPARED)),
  );
  switch (howFar(told, console)) {
    case "not_told":
      return project.questions === "manual"
        ? "In this project a person answers every question."
        : "The coordinator was not told of this question. It waits for you.";
    case "next":
      return "The coordinator reads this question next. You can answer it too.";
    case "held":
      return "The coordinator has not read this question. Its console is held.";
    case "at_it":
      return "The coordinator is at this question. You can answer it too.";
    case "left":
      return "The coordinator has read this question and left it open. It waits for you.";
  }
}

/**
 * Say in the same words who else can let the line of a thread go on. That is the
 * coordinator for a thread that it opened, when the project tells it of its threads.
 * In any other thread and in its own console a person alone does it. Then there is
 * nothing to say.
 */
export function whoLets(
  line: HeldLine,
  project: Project,
  console: Thread,
  runs: RunOfThread[],
  thread: Thread | undefined,
): string | undefined {
  if (thread?.opened_by !== "coordinator" || !project.notices) return undefined;
  const told = whenTold(
    runs,
    (notice) =>
      notice.run_id === line.held_by &&
      (notice.reason === "failed" || notice.reason === "stopped"),
  );
  switch (howFar(told, console)) {
    case "not_told":
      return "The coordinator was not told of it. It waits for you.";
    case "next":
      return "The coordinator reads of it next. You can let the line go on too.";
    case "held":
      return "The coordinator has not read of it. Its console is held.";
    case "at_it":
      return "The coordinator is at it. You can let the line go on too.";
    case "left":
      return "The coordinator has read of it and left the line held. It waits for you.";
  }
}

/** The newest run of the console that began with such a notice. */
function whenTold(runs: RunOfThread[], isIt: (notice: Notice) => boolean) {
  return runs.findLast((run) => run.notices.some(isIt));
}

/** How far the coordinator is with what a run of the console told it. */
function howFar(told: RunOfThread | undefined, console: Thread) {
  switch (told?.state) {
    case undefined:
      return "not_told";
    case "waiting":
      return console.held_by === null ? "next" : "held";
    case "opened":
    case "running":
      return "at_it";
    default:
      return "left";
  }
}
