import type { Project, RunOfThread, Thread, WaitingForPerson } from "../api/types";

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
  const told = runs.findLast((run) =>
    run.notices.some(
      (notice) =>
        notice.reason === "asks" &&
        notice.run_id === one.run_id &&
        question.startsWith(notice.text.slice(0, COMPARED)),
    ),
  );
  if (told === undefined) {
    return project.questions === "manual"
      ? "In this project a person answers every question."
      : "The coordinator was not told of this question. It waits for you.";
  }
  if (told.state === "waiting") {
    return console.held_by === null
      ? "The coordinator reads this question next. You can answer it too."
      : "The coordinator has not read this question. Its console is held.";
  }
  if (told.state === "running" || told.state === "opened") {
    return "The coordinator is at this question. You can answer it too.";
  }
  return "The coordinator has read this question and left it open. It waits for you.";
}
