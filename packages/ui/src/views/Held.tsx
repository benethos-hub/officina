import type { RunOfThread, Thread } from "../api/types";
import { Button } from "../blocks/Button";
import { letLineGoOn } from "../live/threads";
import { useSending } from "./sending";
import "./turn.css";

/** Says why the line of a thread is held, and lets it go on. */
export function Held({ thread, runs }: { thread: Thread; runs: RunOfThread[] }) {
  const { sending, failed, send } = useSending();
  const waiting = runs.filter((run) => run.state === "waiting").length;
  return (
    <div className="note held">
      <p>
        {reasonOf(thread, runs)}
        {waiting > 0 && ` ${String(waiting)} in line.`}
      </p>
      <Button small disabled={sending} onClick={() => void send(() => letLineGoOn(thread.id))}>
        Let the line go on
      </Button>
      {failed !== null && <p role="alert">{failed}</p>}
    </div>
  );
}

function reasonOf(thread: Thread, runs: RunOfThread[]): string {
  if (thread.held_for === "notices") {
    return (
      "The coordinator worked several times in a row without a text of yours. It goes" +
      " on when you write to it or let the line go on."
    );
  }
  const holding = runs.find((run) => run.id === thread.held_by);
  const why =
    holding === undefined
      ? ""
      : `Run ${String(holding.place)} ${holding.state === "failed" ? "failed" : "was stopped"}. `;
  return `${why}The line is held until you let it go on.`;
}
