import { useState } from "react";

import type { HeldLine, RunOfThread, Thread } from "../api/types";
import { Ask } from "../blocks/Ask";
import { Button, Buttons } from "../blocks/Button";
import { Link } from "../blocks/Link";
import { letLineGoOn } from "../live/threads";
import { useMay } from "./access";
import { projectAddress, runAddress, threadAddress } from "./address";
import { useSending } from "./sending";
import { Time } from "./Time";
import "./turn.css";

/** Says on the page of a thread why its line is held, and lets it go on. */
export function Held({ thread, runs }: { thread: Thread; runs: RunOfThread[] }) {
  const { sending, failed, send } = useSending();
  const mayAct = useMay("operate");
  const waiting = runs.filter((run) => run.state === "waiting").length;
  return (
    <div className="note held">
      <p>
        {reasonOf(thread, runs, mayAct)}
        {waiting > 0 && ` ${String(waiting)} in line.`}
      </p>
      {mayAct && (
        <Button small disabled={sending} onClick={() => void send(() => letLineGoOn(thread.id))}>
          Let the line go on
        </Button>
      )}
      {failed !== null && <p role="alert">{failed}</p>}
    </div>
  );
}

function reasonOf(thread: Thread, runs: RunOfThread[], mayLet: boolean): string {
  if (thread.held_for === "notices") {
    return mayLet
      ? "The coordinator worked several times in a row without a text of yours. It goes" +
          " on when you write to it or let the line go on."
      : "The coordinator worked several times in a row without a text of a person. It" +
          " goes on when somebody writes to it or lets the line go on.";
  }
  const holding = runs.find((run) => run.id === thread.held_by);
  const why = holding === undefined ? "" : `Run ${String(holding.place)} ${endOf(holding)}. `;
  const who = mayLet ? "you let" : "somebody lets";
  return `${why}The line is held until ${who} it go on.`;
}

function endOf({ state }: Pick<RunOfThread, "state">): string {
  return state === "failed" ? "failed" : "was stopped";
}

interface EntryProps {
  line: HeldLine;
  /** Who else can let the line go on. */
  note?: string | undefined;
}

/**
 * A line that is held while runs wait in it, among what waits for a person. It says
 * which run holds it. A person looks there first to see why.
 */
export function HeldEntry({ line, note }: EntryProps) {
  // The entry goes away when the server says that the line goes on.
  const [sent, setSent] = useState(false);
  const { sending, failed, send } = useSending();
  const mayAct = useMay("operate");
  const holding = (
    <Link href={runAddress(line.held_by)}>{`Run ${String(line.place)}`}</Link>
  );

  function letGoOn() {
    void send(async () => {
      await letLineGoOn(line.thread_id);
      setSent(true);
    });
  }

  return (
    <Ask
      label={`The held line of ${line.thread} in ${line.project}`}
      way={[
        { label: line.project, address: projectAddress(line.project_id) },
        { label: line.thread, address: threadAddress(line.thread_id) },
      ]}
      since={
        <>
          held up since <Time value={line.since} />
        </>
      }
    >
      <h3>{line.kind === "console" ? "The console is held" : "The thread is held"}</h3>
      {line.held_for === "notices" ? (
        <p>
          The coordinator worked several times in a row without a text of yours, the last
          time in {holding}. So {sayWaiting(line)}. It goes on when you write to it or let
          the line go on.
        </p>
      ) : (
        <p>
          {holding} {endOf(line)}, so {sayWaiting(line)} until the line goes on.
        </p>
      )}
      {note !== undefined && <p className="hint">{note}</p>}
      {mayAct && (
        <Buttons>
          <Button disabled={sending || sent} onClick={letGoOn}>
            Let the line go on
          </Button>
        </Buttons>
      )}
      {failed !== null && <p role="alert">{failed}</p>}
    </Ask>
  );
}

/** How much stands still. In a console it can be a run that a notice began. */
function sayWaiting({ kind, in_line: count }: HeldLine): string {
  const what = kind === "console" ? "run" : "task";
  return count === 1 ? `1 ${what} waits` : `${String(count)} ${what}s wait`;
}
