import type { SubmitEvent } from "react";

import type { Thread } from "../api/types";
import { enterTask } from "../live/threads";
import { useSending } from "./sending";

interface Props {
  thread: Thread;
  /** What stands in the field. */
  task: string;
  setTask: (task: string) => void;
}

/** The field for the next task of a thread. */
export function NextTask({ thread, task, setTask }: Props) {
  const { sending, failed, send } = useSending();
  const cannot = sending || task.trim() === "";

  function enter(letLineGoOn: boolean) {
    void send(async () => {
      await enterTask(thread.id, task, letLineGoOn);
      setTask("");
    });
  }

  return (
    <form
      className="card pad compose"
      onSubmit={(submitted: SubmitEvent) => {
        submitted.preventDefault();
        enter(thread.held_by !== null);
      }}
    >
      <textarea
        aria-label="The next task"
        placeholder="The next task of this thread. It builds on what the runs above left."
        rows={3}
        // The limit of a text in the contract of the server.
        maxLength={16_000}
        value={task}
        onChange={(changed) => {
          setTask(changed.target.value);
        }}
      />
      <div className="marks">
        <span className="hint grow">It runs after the ones in line.</span>
        {thread.held_by !== null && (
          <button
            type="button"
            disabled={cannot}
            onClick={() => {
              enter(false);
            }}
          >
            Add it to wait
          </button>
        )}
        <button type="submit" disabled={cannot}>
          {thread.held_by === null
            ? "Add the task"
            : "Add it and let the line go on"}
        </button>
      </div>
      {failed !== null && <p role="alert">{failed}</p>}
    </form>
  );
}
