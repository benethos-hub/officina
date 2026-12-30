import { useState } from "react";

import { RefusedError } from "../api/post";
import type { OpenPoint, Point, PointDecision, PointQuestion } from "../api/types";
import { Ask } from "../blocks/Ask";
import { Button, Buttons, HintedButton, HintedButtons } from "../blocks/Button";
import { Written } from "../blocks/Card";
import { Choice, Choices } from "../blocks/Choice";
import { Area, Check, Form } from "../blocks/Form";
import type { Step } from "../blocks/PageHead";
import { decideOnPoint, losesPlace } from "../live/memory";
import { MAX_INSTRUCTIONS, changeProject } from "../live/projects";
import { useActing } from "./acting";
import { Gone } from "./Gone";
import { showHidden } from "./hidden";
import "./memory.css";
import { OwnWords } from "./OwnWords";
import { PointInCard } from "./PointInCard";
import { sayPoint } from "./sayPoint";
import { Time } from "./Time";
import { WhatGoes } from "./WhatGoes";

interface Props {
  question: PointQuestion;
  point: OpenPoint;
  way: Step[];
  /** For a low place, as above the text field of the console. The reasons are folded. */
  short: boolean;
}

/** What the parts of the card share. */
interface PartProps extends Pick<Props, "question" | "point" | "short"> {
  busy: boolean;
  /** Decide on the point. The words say in front of it what was done. */
  decide: (decision: PointDecision, done: string) => void;
}

/**
 * A point about which the coordinator is unsure. A person decides on it, on whichever page
 * the card stands. Each button says what follows from it. The decision holds at once.
 */
export function AskedPoint({ question, point, way, short }: Props) {
  const [writing, setWriting] = useState(false);
  const { busy, failed, act } = useActing(question);
  const replaced = point.entries.filter((one) => one.state === "in_use");
  const offers = offersOf(point);

  function decide(decision: PointDecision, done: string) {
    act(async () => {
      await decideOnPoint(point.id, decision);
      const { kind, text } = decision;
      const entry = { kind: kind ?? point.kind, text: text ?? point.text };
      return { words: `${done} ${sayPoint(entry)}`, points: [point.id] };
    });
  }

  /** The new instructions hold what the point says, so it is left out. */
  function changeInstructions(instructions: string) {
    act(async () => {
      await changeProject(question.project_id, { instructions });
      const changed = "The instructions are changed.";
      const reason = "The instructions of the project hold it now.";
      try {
        await decideOnPoint(point.id, { answer: "leave", reason });
      } catch (error) {
        // Somebody else decided on the point meanwhile. The instructions are new all the same.
        if (!(error instanceof RefusedError)) throw error;
        throw new RefusedError(`${changed} ${error.message}`);
      }
      // An undo would bring the point back and not the instructions.
      return { words: `${changed} Left out: ${sayPoint(point)}` };
    });
  }

  const part = { question, point, short, busy, decide };
  return (
    <Ask
      label="A point for the memory"
      way={way}
      since={
        <>
          the coordinator asks, since <Time value={question.since} />
        </>
      }
    >
      {question.instructions !== null ? (
        <AgainstInstructions
          {...part}
          instructions={question.instructions}
          change={changeInstructions}
        />
      ) : replaced.length > 0 ? (
        <Against {...part} replaced={replaced} />
      ) : (
        <WhetherAtAll {...part} />
      )}
      {question.instructions === null &&
        (writing ? (
          <OwnWords
            point={point}
            follows={
              replaced.length > 0
                ? `, and ${takesPlaceOf(replaced.length, "takes")}`
                : offers.length > 0
                  ? `, and takes the place of ${offers.length === 1 ? "that one" : "those"}`
                  : ""
            }
            busy={busy}
            keep={(words) => {
              decide({ answer: "take", ...words }, "Written.");
            }}
            cancel={() => {
              setWriting(false);
            }}
          />
        ) : (
          <p className="otherwise">
            <Button
              small
              onClick={() => {
                setWriting(true);
              }}
            >
              {replaced.length === 0
                ? "I write the entry myself"
                : "Neither, I write the entry myself"}
            </Button>
          </p>
        ))}
      {failed !== null && <p role="alert">{failed}</p>}
    </Ask>
  );
}

/** The offers that go too when a person takes the point in. That is rare. */
function offersOf({ entries }: OpenPoint): Point[] {
  return entries.filter((one) => one.state === "offered");
}

function takesPlaceOf(count: number, takes: string): string {
  return `${takes} the place of ${count === 1 ? "the old one" : `these ${String(count)}`}`;
}

/** Who marked the point: the agents of a thread, or the coordinator in the console. */
function sayFound({ thread_id: thread }: PointQuestion): string {
  return thread === null ? "The coordinator found something" : "A thread found something";
}

function Says({ question }: { question: PointQuestion }) {
  if (question.question === null) return null;
  return (
    <p className="says">
      <b>The coordinator says:</b> {showHidden(question.question)}
    </p>
  );
}

/** The new point speaks against what the memory holds. Both stand side by side. */
function Against(props: PartProps & { replaced: Point[] }) {
  const { question, point, replaced, short, busy, decide } = props;
  const [both, setBoth] = useState(false);
  const isOne = replaced.length === 1;
  const place = `It ${takesPlaceOf(replaced.length, "takes")}.`;
  const gone = `No agent gets ${isOne ? "the old one" : "them"} any more.`;
  const pin = replaced.some((one) => one.pinned) ? " It gets the pin when it fits." : "";
  return (
    <>
      <h3>{isOne ? "Which of these two holds?" : "Which of these hold?"}</h3>
      {!short && <p className="hint">{sayFound(question)} that speaks against the memory.</p>}
      <Says question={question} />
      <Choices tight={short}>
        <Choice
          title="In the memory now"
          button={
            <HintedButton
              hint="The new one is left out."
              disabled={busy}
              onClick={() => {
                const stays = isOne ? "The entry stays." : "The entries stay.";
                const reason = "What the memory says stays as it is.";
                decide({ answer: "leave", reason }, `${stays} Left out:`);
              }}
            >
              {isOne ? "Keep this one" : "Keep these"}
            </HintedButton>
          }
        >
          {replaced.map((one) => (
            <PointInCard key={one.id} point={one} short={short} />
          ))}
        </Choice>
        <Choice
          title="New"
          button={
            <HintedButton
              hint={
                both
                  ? `${isOne ? "Both" : "All of them"} are in the memory then.`
                  : `${short ? place : `${place} ${gone}`}${pin}`
              }
              disabled={busy}
              onClick={() => {
                decide({ answer: "take", both_hold: both }, "Taken in.");
              }}
            >
              Take the new one
            </HintedButton>
          }
        >
          <PointInCard point={point} short={short} />
          <WhatGoes entries={offersOf(point)} />
          <Check
            label={isOne ? "The old one holds too" : "The old ones hold too"}
            checked={both}
            change={setBoth}
          />
        </Choice>
      </Choices>
    </>
  );
}

/** No entry in use loses its place. A person says whether the point goes in. */
function WhetherAtAll({ question, point, short, busy, decide }: PartProps) {
  const { entries, kind } = point;
  const offers = offersOf(point);
  const gone = entries.filter((one) => !losesPlace(one));
  const binds = entries.length === 0 && (kind === "decision" || kind === "convention");

  function sayPlaces(): string {
    if (offers.length > 0) {
      return ` ${offers.length === 1 ? "That one is" : "Those are"} out of date then.`;
    }
    return gone.length > 0 ? " No entry loses its place." : "";
  }

  return (
    <>
      <h3>{binds ? "Should this hold for all later work?" : "Should this go into the memory?"}</h3>
      {!short && gone.length > 0 && (
        <p className="hint">What it speaks against is no longer in use.</p>
      )}
      <Says question={question} />
      <Choices tight={short}>
        {gone.map((one) => (
          <Choice key={one.id} title="It speaks against this one">
            <PointInCard point={one} short={short} />
            <Gone state={one.state} />
          </Choice>
        ))}
        <Choice title={gone.length === 0 ? undefined : "New"}>
          <PointInCard point={point} short={short} />
          <WhatGoes entries={offers} />
          <HintedButtons>
            <HintedButton
              hint={`The agents of every thread can look it up.${sayPlaces()}`}
              disabled={busy}
              onClick={() => {
                decide({ answer: "take" }, "Taken in.");
              }}
            >
              Take it in
            </HintedButton>
            <HintedButton
              hint={
                question.thread_id === null
                  ? "No later agent reads it."
                  : "Its own thread alone keeps it."
              }
              disabled={busy}
              onClick={() => {
                decide({ answer: "leave" }, "Left out.");
              }}
            >
              Leave it out
            </HintedButton>
          </HintedButtons>
        </Choice>
      </Choices>
    </>
  );
}

interface InstructionsProps extends PartProps {
  instructions: string;
  change: (instructions: string) => void;
}

/**
 * The point speaks against the instructions of the project. A person alone changes those,
 * and can do it here. The point is left out in both cases.
 */
function AgainstInstructions(props: InstructionsProps) {
  const { question, point, instructions, short, busy, decide, change } = props;
  const [text, setText] = useState<string | null>(null);
  return (
    <>
      <h3>Do the instructions still hold?</h3>
      {!short && (
        <p className="hint">
          {sayFound(question)} that speaks against the instructions of the project.
        </p>
      )}
      <Says question={question} />
      <Choices tight={short}>
        <Choice
          title="The instructions now"
          button={
            <HintedButton
              hint="The new one is left out."
              disabled={busy}
              onClick={() => {
                const reason = "The instructions of the project stay as they are.";
                decide({ answer: "leave", reason }, "The instructions stay. Left out:");
              }}
            >
              Keep them as they are
            </HintedButton>
          }
        >
          {/* They can be long. The keys reach what does not fit. */}
          <div className="inbox" role="group" aria-label="The instructions" tabIndex={0}>
            <Written>{showHidden(instructions)}</Written>
          </div>
        </Choice>
        <Choice
          title="New"
          button={
            <HintedButton
              aria-expanded={text !== null}
              hint="You write them here."
              disabled={busy}
              onClick={() => {
                setText(text === null ? instructions : null);
              }}
            >
              Change the instructions
            </HintedButton>
          }
        >
          <PointInCard point={point} short={short} />
        </Choice>
      </Choices>
      {point.entries.map((one) => (
        <div key={one.id} className="also">
          <p className="hint">It also speaks against this entry, which stays as it is:</p>
          <PointInCard point={one} short />
        </div>
      ))}
      {text !== null && (
        <Form
          label="Change the instructions"
          send={() => {
            change(text);
          }}
        >
          <Area
            label="Instructions of the project"
            value={text}
            change={setText}
            rows={6}
            required
            maxLength={MAX_INSTRUCTIONS}
            hint="Every agent of the project gets them from its next task on. The point is left out, since the instructions hold it then."
          />
          <Buttons>
            <Button look="main" type="submit" disabled={busy}>
              Keep the instructions
            </Button>
            <Button
              onClick={() => {
                setText(null);
              }}
            >
              Cancel
            </Button>
          </Buttons>
        </Form>
      )}
    </>
  );
}
