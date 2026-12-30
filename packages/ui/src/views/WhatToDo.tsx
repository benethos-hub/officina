import { useState } from "react";

import type { Point, Project } from "../api/types";
import { Button, Buttons, HintedButton, HintedButtons } from "../blocks/Button";
import { Check } from "../blocks/Form";
import {
  blockPoint,
  changeEntry,
  decideOnPoint,
  losesPlace,
  newestDecision,
  putBack,
  undoDecision,
} from "../live/memory";
import { useActing } from "./acting";
import { giveToInstructions } from "./forInstructions";
import "./memory.css";
import { isOfConsole } from "./ofPoints";
import { OwnWords } from "./OwnWords";
import { sayPoint } from "./sayPoint";
import { WhatGoes } from "./WhatGoes";

interface Props {
  entry: Point;
  /** What loses its place when it comes to use. Null while that loads. */
  against: Point[] | null;
  project: Project;
  /** How many characters all pinned entries take together. */
  pinned: number;
  /** Open the form for its words. */
  change: () => void;
}

/** What a person can do with an entry. It holds at once, and the page says how to undo it. */
export function WhatToDo(props: Props) {
  const { entry } = props;
  switch (entry.state) {
    case "in_use":
      return <WhileInUse {...props} />;
    case "blocked":
      return newestDecision(entry) === null ? null : <TakeBlockOff entry={entry} />;
    case "taken_back":
      return null;
    default:
      return <PutToUse {...props} />;
  }
}

/** Do something with an entry and say it. A button of the page can take it back then. */
function usePut(entry: Point) {
  const { busy, failed, act } = useActing(entry);
  function put(
    done: string,
    request: () => Promise<void>,
    words: Pick<Point, "kind" | "text"> = entry,
  ) {
    act(async () => {
      await request();
      return { words: `${done} ${sayPoint(words)}`, points: [entry.id] };
    });
  }
  return { busy, put, refusal: failed !== null && <p role="alert">{failed}</p> };
}

function WhileInUse({ entry, project, pinned, change }: Omit<Props, "against">) {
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

/**
 * Buttons for a point that no agent reads. Before a person puts it to use, the page says
 * what loses its place, or that no entry does.
 */
function PutToUse({ entry, against }: Pick<Props, "entry" | "against">) {
  const { busy, put, refusal } = usePut(entry);
  const [both, setBoth] = useState(false);
  const [writing, setWriting] = useState(false);
  const isOffered = entry.state === "offered";
  const isOld = entry.state === "out_of_date";
  const lost = (against ?? []).filter(losesPlace);
  const isOne = lost.length === 1;
  // Nobody has decided on an offer. So it does not hold beside the point, it only stays.
  const hasOffer = lost.some((one) => one.state === "offered");

  function sayBoth(): string {
    if (hasOffer) return isOne ? "Leave that one as it is" : "Leave those as they are";
    return isOne ? "That one holds too" : "Those hold too";
  }

  function follows(): string {
    if (against === null) return "";
    if (lost.length === 0) {
      return "The agents of every thread can look it up then. No entry loses its place.";
    }
    if (both && hasOffer) return "The agents of every thread can look it up then.";
    if (both) return `${isOne ? "Both" : "All of them"} are in the memory then.`;
    const pin = lost.some((one) => one.pinned) ? " It gets the pin when it fits." : "";
    return `${isOne ? "That one is" : "Those are"} out of date then.${pin}`;
  }

  function use() {
    if (isOffered) {
      put("Taken in.", () => decideOnPoint(entry.id, { answer: "take", both_hold: both }));
    } else {
      put(isOld ? "In use again." : "Taken in.", () => putBack(entry.id, both));
    }
  }

  return (
    <div className="todo">
      <WhatGoes entries={against ?? []} hadPlace={isOld} />
      {lost.length > 0 && (
        <Check label={sayBoth()} checked={both} change={setBoth} />
      )}
      {writing ? (
        <OwnWords
          point={entry}
          follows={
            lost.length === 0 || both ? "" : `, and takes the place of ${isOne ? "that one" : "those"}`
          }
          busy={busy}
          keep={(words) => {
            const decision = { answer: "take", ...words, both_hold: both } as const;
            put("Written.", () => decideOnPoint(entry.id, decision), words);
          }}
          cancel={() => {
            setWriting(false);
          }}
        />
      ) : (
        <HintedButtons>
          <HintedButton small disabled={busy || against === null} hint={follows()} onClick={use}>
            {isOld ? "Use it again" : "Take it in"}
          </HintedButton>
          {isOffered && (
            <HintedButton
              small
              disabled={busy}
              hint={
                isOfConsole(entry) ? "No later agent reads it." : "Its own thread alone keeps it."
              }
              onClick={() => {
                put("Left out.", () => decideOnPoint(entry.id, { answer: "leave" }));
              }}
            >
              Leave it out
            </HintedButton>
          )}
        </HintedButtons>
      )}
      {isOffered && !writing && (
        <Button
          small
          onClick={() => {
            setWriting(true);
          }}
        >
          I write the entry myself
        </Button>
      )}
      {refusal}
    </div>
  );
}

/** What was blocked is as it was before then. For that there is no way back in turn. */
function TakeBlockOff({ entry }: { entry: Point }) {
  const words = `The block is taken off. ${sayPoint(entry)}`;
  const { busy, refusal, takeBack } = useTakeBack(entry, words);
  return (
    <div className="todo">
      <HintedButton
        small
        disabled={busy}
        hint="It is as it was before then."
        onClick={takeBack}
      >
        Take the block off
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
