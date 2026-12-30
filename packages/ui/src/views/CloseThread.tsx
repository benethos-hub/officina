import type { Project } from "../api/types";
import { Ask } from "../blocks/Ask";
import { Button } from "../blocks/Button";
import { closeThread } from "../live/threads";
import { movesStart, whyNothingMoves } from "./result";
import { useSending } from "./sending";
import "./result.css";

interface Props {
  threadId: string;
  /** The project of the thread, or null while it loads. */
  project: Project | null;
  /** A run of the thread works or waits. The server takes no result before its end. */
  atWork: boolean;
  /** The thread stays open. */
  cancel: () => void;
}

/**
 * The question before a thread is closed: is its result taken or given up.
 *
 * Neither choice is the one that the Enter key picks. A result is taken by a
 * person who pressed its button.
 */
export function CloseThread({ threadId, project, atWork, cancel }: Props) {
  const { sending, failed, send } = useSending();
  const close = (takeResult: boolean) => {
    void send(() => closeThread(threadId, takeResult));
  };
  return (
    <Ask label="Close the thread" putAway={cancel}>
      <h3>Is the result of this thread taken?</h3>
      <div className="choices">
        <div>
          <Button
            disabled={sending || atWork}
            onClick={() => {
              close(true);
            }}
          >
            Take the result
          </Button>
          <p className="hint">{atWork ? NOT_YET : onTaking(project)}</p>
        </div>
        <div>
          <Button
            disabled={sending}
            onClick={() => {
              close(false);
            }}
          >
            Give the result up
          </Button>
          <p className="hint">
            The work stays on the branch of the thread. New threads do not start with it.
            {atWork && " A run that works or waits still has its turn."}
          </p>
        </div>
      </div>
      {failed !== null && <p role="alert">{failed}</p>}
      <Button small onClick={cancel}>
        Do not close
      </Button>
    </Ask>
  );
}

const NOT_YET =
  "A run of the thread works or waits. The result can be taken when all are at their end.";

/** What taking a result means in this project. */
function onTaking(project: Project | null): string {
  if (project === null) return "The result is confirmed.";
  if (movesStart(project)) {
    return "The work comes into the start of the project. New threads then start with it.";
  }
  return `The result is confirmed. ${whyNothingMoves(project)}`;
}
