import type { PointPage, Project, Thread } from "../api/types";
import { Ask } from "../blocks/Ask";
import { Button, HintedButton, HintedButtons } from "../blocks/Button";
import { closeThread } from "../live/threads";
import { movesStart, whyNothingMoves } from "./result";
import { useSending } from "./sending";
import { StillInUse } from "./StillInUse";

interface Props {
  thread: Thread;
  /** The project of the thread, or null while it loads. */
  project: Project | null;
  /** What the project made from the points of the thread. */
  entries: PointPage | null;
  /** A run of the thread works or waits. The server takes no result before its end. */
  atWork: boolean;
  /** The line is held. What waits in it does not begin by itself. */
  held: boolean;
  /** The thread stays open. */
  cancel: () => void;
}

/**
 * The question before a thread is closed: is its result taken or given up.
 *
 * Neither choice is the one that the Enter key picks. A result is taken by a
 * person who pressed its button.
 */
export function CloseThread({ thread, project, entries, atWork, held, cancel }: Props) {
  const { sending, failed, send } = useSending();
  const close = (takeResult: boolean) => {
    void send(() => closeThread(thread.id, takeResult));
  };
  return (
    <Ask label="Close the thread" putAway={cancel}>
      <h3>Is the result of this thread taken?</h3>
      <HintedButtons>
        <HintedButton
          disabled={sending || atWork}
          onClick={() => {
            close(true);
          }}
          hint={atWork ? (held ? HELD_UP : NOT_YET) : onTaking(project)}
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
              The work stays on the branch of the thread. New threads do not start with it.
              {atWork && !held && " A run that works or waits still has its turn."}
              {atWork && held && " What waits begins when the line goes on."}{" "}
              <StillInUse thread={thread} entries={entries} />
            </>
          }
        >
          Give the result up
        </HintedButton>
      </HintedButtons>
      {failed !== null && <p role="alert">{failed}</p>}
      <Button small onClick={cancel}>
        Do not close
      </Button>
    </Ask>
  );
}

const NOT_YET =
  "A run of the thread works or waits. The result can be taken when all are at their end.";

const HELD_UP =
  "A task waits in the line, and the line is held. Let it go on or take the task out first.";

/** What taking a result means in this project. */
function onTaking(project: Project | null): string {
  if (project === null) return "The result is confirmed.";
  if (movesStart(project)) {
    return "The work comes into the start of the project. New threads then start with it.";
  }
  return `The result is confirmed. ${whyNothingMoves(project)}`;
}
