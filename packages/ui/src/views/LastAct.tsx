import { useEffect } from "react";

import { Button } from "../blocks/Button";
import { Spoken } from "../blocks/Unseen";
import { undoDecision } from "../live/memory";
import { forgetDone, sayDone, useDoneLast } from "./doneLast";
import "./memory.css";
import { oneByOne } from "./oneByOne";
import { useSending } from "./sending";

/** Says what a person did last with the memory, on the page where it was done. */
export function LastAct() {
  const done = useDoneLast();
  const { sending, failed, send } = useSending();
  // It is said once. Whoever comes back to the page finds it as it is.
  useEffect(() => forgetDone, []);

  function undo(points: number[]) {
    void send(async () => {
      // A later one can have changed what an earlier one did, so the last goes first.
      const { done, refused } = await oneByOne(points.toReversed(), undoDecision);
      const what = done.length === 1 ? "The decision is" : "The decisions are";
      sayDone([`${what} taken back.`, ...refused].join(" "));
    });
  }

  return (
    <>
      <Spoken>{done?.words ?? ""}</Spoken>
      {done !== null && (
        <div className="acted">
          <p>{done.words}</p>
          {done.points.length > 0 && (
            <Button
              small
              disabled={sending}
              onClick={() => {
                undo(done.points);
              }}
            >
              Undo
            </Button>
          )}
          <Button small onClick={forgetDone}>
            Close
          </Button>
          {failed !== null && <p role="alert">{failed}</p>}
        </div>
      )}
    </>
  );
}
