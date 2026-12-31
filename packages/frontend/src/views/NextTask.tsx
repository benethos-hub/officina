import type { Thread } from "../api/types";
import { Button } from "../blocks/Button";
import { whyHeld } from "../blocks/FileAtField";
import { TextField } from "../blocks/TextField";
import { enterTask } from "../live/threads";
import { useFilesIn } from "./heldFiles";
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
  const held = thread.held_by !== null;
  const files = useFilesIn(thread.project_id);

  function enter(letLineGoOn: boolean) {
    void send(async () => {
      await enterTask(thread.id, task, letLineGoOn, files.ids);
      setTask("");
      files.sent();
    });
  }

  return (
    <TextField
      label="The next task"
      placeholder="The next task of this thread. It builds on what the runs above left."
      text={task}
      change={setTask}
      send={() => {
        enter(held);
      }}
      button={held ? "Add it and let the line go on" : "Add the task"}
      sending={sending}
      // The limit of a text in the contract of the server.
      most={16_000}
      hint={`The task runs after the ones in line.${files.about === undefined ? "" : ` ${files.about}`}`}
      failed={failed}
      files={files.field}
    >
      {held && (
        <Button
          disabled={sending || task.trim() === "" || whyHeld(files.field.held) !== null}
          onClick={() => {
            enter(false);
          }}
        >
          Add it to wait
        </Button>
      )}
    </TextField>
  );
}
