import { useState } from "react";

import type { Point, Project } from "../api/types";
import { Button, Buttons, HintedButton } from "../blocks/Button";
import { Check } from "../blocks/Form";
import {
  blockPoint,
  changeEntry,
  newestDecision,
  putBack,
  undoDecision,
} from "../live/memory";
import { useActing } from "./acting";
import { giveToInstructions } from "./forInstructions";
import "./memory.css";
import { sayPoint } from "./sayPoint";

interface Props {
  entry: Point;
  project: Project;
  /** How many characters all pinned entries take together. */
  pinned: number;
  /** Open the form for its words. */
  change: () => void;
}

/** What a person can do with an entry. It holds at once, and the page says how to undo it. */
export function WhatToDo(props: Props) {
  const { entry } = props;
  if (entry.state === "in_use") return <WhileInUse {...props} />;
  if (entry.state === "out_of_date") return <UseAgain entry={entry} />;
  if (newestDecision(entry) === null) return null;
  if (entry.state === "left_out") {
    return (
      <TakeBack
        entry={entry}
        name="Decide on it again"
        hint="It waits for you then, with every other point that the same decision left out."
        done="Offered again. It waits for your decision."
      />
    );
  }
  if (entry.state === "blocked") {
    return (
      <TakeBack
        entry={entry}
        name="Take the block off"
        hint="It is as it was before then."
        done="The block is taken off."
      />
    );
  }
  return null;
}

/** Do something with an entry and say it. A button of the page can take it back then. */
function usePut(entry: Point) {
  const { busy, failed, act } = useActing(entry);
  function put(done: string, request: () => Promise<void>) {
    act(async () => {
      await request();
      return { words: `${done} ${sayPoint(entry)}`, points: [entry.id] };
    });
  }
  return { busy, put, refusal: failed !== null && <p role="alert">{failed}</p> };
}

function WhileInUse({ entry, project, pinned, change }: Props) {
  const { busy, put, refusal } = usePut(entry);
  const size = entry.characters ?? 0;
  const free = Math.max(0, (project.pinned_size ?? 0) - pinned);
  const fits = entry.pinned || size <= free;
  const pin = entry.pinned
    ? { name: "Take the pin off", done: "It no longer goes along with every task." }
    : { name: "Pin it", done: "It goes along with every task now." };
  return (
    <div className="todo">
      <Buttons>
        <Button
          small
          disabled={busy || !fits}
          onClick={() => {
            put(pin.done, () => changeEntry(entry.id, { pinned: !entry.pinned }));
          }}
        >
          {pin.name}
        </Button>
        <Button small disabled={busy} onClick={change}>
          Change
        </Button>
        <Button
          small
          disabled={busy}
          onClick={() => {
            put("Blocked. No agent reads it any more.", () => blockPoint(entry.id));
          }}
        >
          Block
        </Button>
        <Button
          small
          onClick={() => {
            giveToInstructions(project.id, entry.text);
          }}
        >
          Add to the instructions
        </Button>
      </Buttons>
      {!fits && (
        <p className="hint">
          It has {size.toLocaleString()} characters. Only {free.toLocaleString()} are free among
          the pinned entries.
        </p>
      )}
      {refusal}
    </div>
  );
}

function UseAgain({ entry }: { entry: Point }) {
  const { busy, put, refusal } = usePut(entry);
  const [both, setBoth] = useState(false);
  const hasOther = entry.replaced_by !== null;
  const exchange = "It takes its place back. The one that has it now is out of date then.";
  return (
    <div className="todo">
      {hasOther && (
        <Check label="The one that took its place holds too" checked={both} change={setBoth} />
      )}
      <HintedButton
        small
        disabled={busy}
        hint={
          hasOther && !both
            ? exchange
            : `The agents of every thread can look ${hasOther ? "both" : "it"} up then.`
        }
        onClick={() => {
          put("In use again.", () => putBack(entry.id, both));
        }}
      >
        Use it again
      </HintedButton>
      {refusal}
    </div>
  );
}

interface TakeBackProps {
  entry: Point;
  name: string;
  hint: string;
  /** What the page says after it. */
  done: string;
}

/** A button that takes the newest decision on an entry back and says what follows. */
function TakeBack({ entry, name, hint, done }: TakeBackProps) {
  const { busy, refusal, takeBack } = useTakeBack(entry, `${done} ${sayPoint(entry)}`);
  return (
    <div className="todo">
      <HintedButton small disabled={busy} hint={hint} onClick={takeBack}>
        {name}
      </HintedButton>
      {refusal}
    </div>
  );
}

/** The small button at the newest decision in the story of an entry. */
export function UndoStep({ entry }: { entry: Point }) {
  // The entry can have other words after it, so it is not named.
  const { busy, refusal, takeBack } = useTakeBack(entry, "The decision is taken back.");
  return (
    <>
      <Button small disabled={busy} onClick={takeBack}>
        Undo
      </Button>
      {refusal}
    </>
  );
}

/** Take the newest decision on an entry back. For that there is no way back in turn. */
function useTakeBack(entry: Point, words: string) {
  const { busy, failed, act } = useActing(entry);
  function takeBack() {
    act(async () => {
      await undoDecision(entry.id);
      return { words };
    });
  }
  return { busy, takeBack, refusal: failed !== null && <p role="alert">{failed}</p> };
}
