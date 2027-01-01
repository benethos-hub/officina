import type { PointPage, Project, RunOfThread, Thread } from "../api/types";
import { Ask } from "../blocks/Ask";
import { Button, HintedButton, HintedButtons } from "../blocks/Button";
import { closeThread } from "../live/threads";
import { isAtWork, leftWork, movesStart, whatIsRequested, whyNothingMoves } from "./result";
import { useSending } from "./sending";
import { StillInUse } from "./StillInUse";

interface Props {
  thread: Thread;
  /** The project of the thread, or null while it loads. */
  project: Project | null;
  /** What the project made from the points of the thread. */
  entries: PointPage | null;
  /** The runs of the thread. */
  runs: RunOfThread[];
  /** The line is held. What waits in it does not begin by itself. */
  held: boolean;
  /** The thread stays open. */
  cancel: () => void;
}

/**
 * The question before a thread is closed: is its result taken or not.
 *
 * Neither choice is the one that the Enter key picks. A result is taken by a
 * person who pressed its button.
 */
export function CloseThread({ thread, project, entries, runs, held, cancel }: Props) {
  const { sending, failed, send } = useSending();
  const atWork = isAtWork(runs);
  const whyNot = whyNotTaken(project, runs, held);
  const close = (takeResult: boolean) => {
    void send(() => closeThread(thread.id, takeResult));
  };
  return (
    <Ask label="Close the thread" putAway={cancel}>
      <h3>Is the result of this thread taken?</h3>
      <HintedButtons>
        <HintedButton
          disabled={sending || whyNot !== null}
          onClick={() => {
            close(true);
          }}
          hint={whyNot ?? onTaking(project, runs)}
        >
          Take the result
        </HintedButton>
        <HintedButton
          disabled={sending}
          onClick={() => {
            close(false);
          }}
          hint={
            <>
              {onClosing(project, runs)}
              {atWork && !held && " A run that works or waits still has its turn."}
              {atWork && held && " What waits begins when the line goes on."}{" "}
              <StillInUse thread={thread} entries={entries} />
            </>
          }
        >
          Close without the result
        </HintedButton>
      </HintedButtons>
      {failed !== null && <p role="alert">{failed}</p>}
      <Button small onClick={cancel}>
        Do not close
      </Button>
    </Ask>
  );
}

const ARCHIVED = "The project is archived. Take it back in its settings first.";

const NOT_YET =
  "A run of the thread works or waits. The result can be taken when all are at their end.";

const HELD_UP =
  "A task waits in the line, and the line is held. Let it go on or take the task out first.";

/** Why the server would not take the result now, or null when it would. */
function whyNotTaken(
  project: Project | null,
  runs: RunOfThread[],
  held: boolean,
): string | null {
  if (project?.archived_at != null) return ARCHIVED;
  if (!isAtWork(runs)) return null;
  return held ? HELD_UP : NOT_YET;
}

/** Say whether a run left a commit, also one that did not finish. */
function hasCommit(runs: RunOfThread[]): boolean {
  return runs.some((run) => run.commit !== null);
}

/** What stays of the thread when it is closed without its result. */
function onClosing(project: Project | null, runs: RunOfThread[]): string {
  const saved = runs.some((run) => (run.files?.length ?? 0) > 0);
  const files = saved ? " The files that the thread saved stay in the project." : "";
  if (hasCommit(runs)) {
    return `The work stays on the branch of the thread. New threads do not start with it.${files}`;
  }
  if (project === null || project.repository === null) {
    return `The result is not confirmed.${files}`;
  }
  const soFar = isAtWork(runs) ? " so far" : "";
  return `The thread changed nothing in the repository${soFar}.${files}`;
}

/** What taking a result means in this project. */
function onTaking(project: Project | null, runs: RunOfThread[]): string {
  if (project === null) return "The result is confirmed.";
  if (project.repository !== null && !leftWork(runs)) {
    const why = hasCommit(runs)
      ? "No run that finished left work"
      : "The thread changed nothing in the repository";
    return `The result is confirmed. ${why}, so nothing is moved.`;
  }
  if (movesStart(project)) {
    return "The work comes into the start of the project. New threads then start with it.";
  }
  return whatIsRequested(project) ?? `The result is confirmed. ${whyNothingMoves(project)}`;
}
