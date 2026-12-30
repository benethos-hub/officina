import { useState } from "react";

import { TextField } from "../blocks/TextField";
import { startRun } from "../live/runs";
import { runAddress } from "./address";

/** The field to start a run without a project. The page of the new run opens. */
export function StartRun() {
  const [task, setTask] = useState("");
  const [starting, setStarting] = useState(false);
  const [failed, setFailed] = useState(false);

  async function start() {
    setStarting(true);
    setFailed(false);
    try {
      const run = await startRun(task);
      window.location.hash = runAddress(run.id);
    } catch {
      setFailed(true);
      setStarting(false);
    }
  }

  return (
    <TextField
      label="Task"
      placeholder="A task for a run without a project"
      text={task}
      change={setTask}
      send={() => void start()}
      button="Start a run"
      sending={starting}
      // The limit of a text in the contract of the server.
      most={16_000}
      hint="The run works on the folder that the worker was started on."
      failed={failed ? "The run could not be started." : null}
    />
  );
}
