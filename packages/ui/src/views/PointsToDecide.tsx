import { useState } from "react";

import type { OpenPoint, PointDecision, PointQuestion } from "../api/types";
import { Ask } from "../blocks/Ask";
import { Button, Buttons } from "../blocks/Button";
import { Picks } from "../blocks/Filters";
import type { Step } from "../blocks/PageHead";
import { decideOnPoint, losesPlace } from "../live/memory";
import { useActing } from "./acting";
import { showHidden } from "./hidden";
import "./memory.css";
import { oneByOne } from "./oneByOne";
import { PointInCard } from "./PointInCard";
import { shortOf } from "./short";
import { Time } from "./Time";
import { WhatGoes } from "./WhatGoes";

type Verdict = "take" | "leave" | "both";

const DECISIONS: Record<Verdict, PointDecision> = {
  take: { answer: "take" },
  leave: { answer: "leave" },
  both: { answer: "take", both_hold: true },
};

const ALONE = [
  { value: "take", label: "Take it in" },
  { value: "leave", label: "Leave it out" },
] as const;
/** The point would take the place of an entry in use. */
const AGAINST = [
  { value: "take", label: "Take the new one" },
  { value: "leave", label: "Keep the old one" },
  { value: "both", label: "Both hold" },
] as const;

/**
 * The points of one thread on which a person decides. They are one question with a verdict
 * for each. Those without a verdict stay in it.
 */
export function PointsToDecide({ question, way }: { question: PointQuestion; way: Step[] }) {
  const { points } = question;
  const [verdicts, setVerdicts] = useState<Partial<Record<number, Verdict>>>({});
  // What was decided goes away when the question is loaded again.
  const { busy, failed, act } = useActing(question);
  const every = points.length;
  const decided = points.flatMap((point) => {
    const verdict = verdicts[point.id];
    return verdict === undefined ? [] : [{ point, verdict }];
  });

  function decide() {
    act(async () => {
      const { done, refused } = await oneByOne(decided, async ({ point, verdict }) => {
        const beside = verdict === "take" && standsBeside(point, decided);
        await decideOnPoint(point.id, DECISIONS[beside ? "both" : verdict]);
      });
      return {
        words: [sayVerdicts(done), ...refused].join(" "),
        points: done.map(({ point }) => point.id),
      };
    });
  }

  return (
    <Ask
      label="Points for the memory"
      way={way}
      since={
        <>
          since <Time value={question.since} />
        </>
      }
    >
      <h3>
        {every === 1
          ? "Should later threads know this?"
          : `Which of these ${String(every)} points should later threads know?`}
      </h3>
      <p className="hint">
        {sayMarked(question)} A person decides on {every === 1 ? "it" : "each one"}.
      </p>
      <ul className="verdicts">
        {points.map((one) => (
          <li key={one.id}>
            <div>
              <PointInCard point={one} short />
              <WhatGoes entries={one.entries} />
            </div>
            <Picks<Verdict>
              label={`Verdict on: ${showHidden(shortOf(one.text))}`}
              choices={[...(one.entries.some(isInUse) ? AGAINST : ALONE)]}
              picked={verdicts[one.id] ?? null}
              pick={(verdict) => {
                setVerdicts({ ...verdicts, [one.id]: verdict });
              }}
              letGo={() => {
                setVerdicts({ ...verdicts, [one.id]: undefined });
              }}
            />
          </li>
        ))}
      </ul>
      <Buttons>
        <Button disabled={busy || decided.length === 0} onClick={decide}>
          {decided.length === every || decided.length === 0
            ? "Decide"
            : `Decide on ${String(decided.length)} of ${String(every)}`}
        </Button>
        <small className="besidebutton">
          {decided.length === every ? "It holds at once." : "What has no verdict stays here."}
        </small>
      </Buttons>
      {failed !== null && <p role="alert">{failed}</p>}
    </Ask>
  );
}

function sayMarked({ thread_id: thread, points }: PointQuestion): string {
  if (thread === null) {
    return `The coordinator marked ${points.length === 1 ? "it" : "them"} itself.`;
  }
  if (points.length === 1) return "An agent of this thread marked it.";
  return "The agents of this thread marked them.";
}

function isInUse({ state }: OpenPoint["entries"][number]): boolean {
  return state === "in_use";
}

/**
 * Say whether a point that a person takes leaves all others in their place.
 *
 * Two points can speak against the same entry, and a person takes both. The first one has
 * its place then, and the second one stands beside the first. An offer in the same card has
 * a verdict of its own, and that one counts for it.
 */
function standsBeside(point: OpenPoint, decided: { point: OpenPoint; verdict: Verdict }[]) {
  const before = decided.slice(
    0,
    decided.findIndex((one) => one.point === point),
  );
  const settled = new Set([
    ...decided.map((one) => one.point.id),
    ...before.flatMap(({ verdict, point: { entries } }) =>
      verdict === "take" ? entries.filter(losesPlace).map((one) => one.id) : [],
    ),
  ]);
  const against = point.entries.filter(losesPlace);
  return against.length > 0 && against.every((one) => settled.has(one.id));
}

/** Say what was decided, as in "2 taken in, 1 left out." */
function sayVerdicts(done: { verdict: Verdict }[]): string {
  const left = done.filter((one) => one.verdict === "leave").length;
  const taken = done.length - left;
  const said = [
    ...(taken > 0 ? [`${String(taken)} taken in`] : []),
    ...(left > 0 ? [`${String(left)} left out`] : []),
  ];
  return `${said.join(", ")}.`;
}
