import { useState } from "react";

import type { Clearing, MemoryArchive } from "../api/types";
import { Ask } from "../blocks/Ask";
import { Button, Buttons, HintedButton, HintedButtons } from "../blocks/Button";
import { clearArchive } from "../live/memory";
import type { Cleared } from "../live/memory";
import { useActing } from "./acting";
import { LastAct } from "./LastAct";
import { saySize } from "./size";

interface Props {
  projectId: string;
  archive: MemoryArchive;
  /** Load the numbers anew. */
  again: () => void;
}

/** The way to make room in the archive of a memory. A first press only shows what would go. */
export function ClearArchive({ projectId, archive, again }: Props) {
  const [opened, setOpened] = useState(false);
  const close = () => {
    setOpened(false);
  };
  return (
    <>
      <LastAct />
      {opened ? (
        <WhatWouldGo projectId={projectId} archive={archive} again={again} close={close} />
      ) : (
        <Buttons>
          <Button
            small
            onClick={() => {
              setOpened(true);
            }}
          >
            Make room
          </Button>
        </Buttons>
      )}
    </>
  );
}

/** How far a person can go, each with its numbers. Its button names exactly these points. */
function WhatWouldGo({ projectId, archive, again, close }: Props & { close: () => void }) {
  const { unreferenced: loose, with_originals: all } = archive;
  const { busy, failed, act } = useActing(archive);

  function remove(what: Cleared, { points, seen }: Clearing) {
    act(async () => {
      try {
        await clearArchive(projectId, what, seen);
      } finally {
        // Also after a refusal, since other points would go by then.
        again();
      }
      close();
      return { words: `${sayPoints(points)} removed from the archive for good.` };
    });
  }

  if (all.points === 0) {
    return (
      <Ask label="Make room in the archive" putAway={close}>
        <h3>Nothing can be removed now</h3>
        <p className="hint">{STAYS}</p>
        <Buttons>
          <Button small onClick={close}>
            Close
          </Button>
        </Buttons>
      </Ask>
    );
  }
  return (
    <Ask label="Make room in the archive" putAway={close}>
      <h3>What is removed for good?</h3>
      <p className="hint">Nobody can take this back. {STAYS}</p>
      <HintedButtons>
        {loose.points > 0 && (
          <HintedButton
            look="risk"
            disabled={busy}
            onClick={() => {
              remove("unreferenced", loose);
            }}
            hint={`Agents marked them, and nobody took them in. That frees ${saySize(loose.size)}.`}
          >
            {`Remove ${count(loose.points)} for good`}
          </HintedButton>
        )}
        {all.points > loose.points && (
          <HintedButton
            look="risk"
            disabled={busy}
            onClick={() => {
              remove("with_originals", all);
            }}
            hint={
              <>
                {loose.points > 0 ? "These, and the originals" : "The originals"} of entries that
                no agent reads any more, and of what closed threads kept. That frees{" "}
                {saySize(all.size)}. {sayWhoLoses(all.lose_original)}
              </>
            }
          >
            {`Remove ${count(all.points)} for good`}
          </HintedButton>
        )}
      </HintedButtons>
      {failed !== null && <p role="alert">{failed}</p>}
      <Button small onClick={close}>
        Keep everything
      </Button>
    </Ask>
  );
}

const STAYS =
  "Nothing goes of a thread that is open or at work, and nothing of the console. The original of an entry in use stays too.";

function count(points: number): string {
  return points === 1 ? "1 point" : `${points.toLocaleString()} points`;
}

function sayPoints(points: number): string {
  return `${count(points)} ${points === 1 ? "was" : "were"}`;
}

/** What stays and was made from something that goes. */
function sayWhoLoses(points: number): string {
  if (points === 0) return "";
  return points === 1
    ? "1 point that stays loses its original. It keeps its own words."
    : `${points.toLocaleString()} points that stay lose their original. They keep their own words.`;
}
