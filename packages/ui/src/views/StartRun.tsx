import { useState } from "react";
import type { SubmitEvent } from "react";

import { startRun } from "../live/runs";

/** The field to start a run. The view of the new run opens. */
export function StartRun() {
  const [task, setTask] = useState("");
  const [starting, setStarting] = useState(false);
  const [failed, setFailed] = useState(false);

  async function start(submitted: SubmitEvent) {
    submitted.preventDefault();
    setStarting(true);
    setFailed(false);
    try {
      const run = await startRun(task);
      window.location.hash = `#/runs/${run.id}`;
    } catch {
      setFailed(true);
      setStarting(false);
    }
  }

  return (
    <form className="form" onSubmit={(submitted) => void start(submitted)}>
      <label htmlFor="task">Task</label>
      <textarea
        id="task"
        rows={3}
        // The limit of a text in the contract of the server.
        maxLength={16_000}
        value={task}
        onChange={(changed) => {
          setTask(changed.target.value);
        }}
      />
      <button type="submit" disabled={starting || task.trim() === ""}>
        Start a run
      </button>
      {failed && <p role="alert">The run could not be started.</p>}
    </form>
  );
}
