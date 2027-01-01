import type { PointPage, Project, RunOfThread, Thread } from "../api/types";
import { Ask } from "../blocks/Ask";
import { Button, HintedButton, HintedButtons } from "../blocks/Button";
import { closeThread } from "../live/threads";
import { isAtWork, leftWork, movesStart, whatIsRequested, whyNothingMoves } from "./result";
import { useSending } from "./sending";
import { StillInUse } from "./StillInUse";
import { isWhereItBelongs, onRequestOfBefore, runsSince, takenUpTo } from "./takenBefore";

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
          hint={whyNot ?? onTaking(thread, project, runs)}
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
              {onClosing(thread, project, runs)}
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
function onClosing(thread: Thread, project: Project | null, runs: RunOfThread[]): string {
  const since = runsSince(thread, runs);
  const upTo = takenUpTo(thread);
  const after = upTo === 0 ? null : `after run ${String(upTo)}`;
  const saved = since.some((run) => (run.files?.length ?? 0) > 0);
  const files = saved ? " The files that the thread saved stay in the project." : "";
  const rest = after === null ? files : `${files} What was taken before stays taken.`;
  if (after !== null && since.length === 0) return `No run came ${after}.${rest}`;
  if (hasCommit(since)) {
    const work = after === null ? "The work" : `What came ${after}`;
    return `${work} stays on the branch of the thread. New threads do not start with it.${rest}`;
  }
  if (project === null || project.repository === null) {
    return `${after === null ? "The result" : `What came ${after}`} is not confirmed.${rest}`;
  }
  const soFar = isAtWork(runs) ? " so far" : "";
  const nothing = "the thread changed nothing in the repository";
  return `${sentence(nothing, after)}${soFar}.${rest}`;
}

/** Begin a sentence with after which run it holds, when somebody took a result before. */
function sentence(words: string, after: string | null): string {
  const all = after === null ? words : `${after} ${words}`;
  return all.charAt(0).toUpperCase() + all.slice(1);
}

/** What taking a result means in this project. */
function onTaking(thread: Thread, project: Project | null, runs: RunOfThread[]): string {
  const since = runsSince(thread, runs);
  const upTo = takenUpTo(thread);
  const after = upTo === 0 || since.length === 0 ? null : `after run ${String(upTo)}`;
  if (since.length === 0 && isWhereItBelongs(thread)) {
    return "It was taken before, and no run came since. Nothing more follows.";
  }
  if (project === null) return "The result is confirmed.";
  // Without a run since then, what was taken before is asked for once more.
  const counted = after === null ? runs : since;
  if (project.repository !== null && !leftWork(counted)) {
    const why = hasCommit(counted)
      ? "no run that finished left work"
      : "the thread changed nothing in the repository";
    return `The result is confirmed. ${sentence(why, after)}, so nothing is moved.`;
  }
  if (movesStart(project)) {
    return "The work comes into the start of the project. New threads then start with it.";
  }
  const requested = whatIsRequested(project);
  if (requested !== null) return `${requested}${onRequestOfBefore(thread)}`;
  return `The result is confirmed. ${whyNothingMoves(project)}`;
}
