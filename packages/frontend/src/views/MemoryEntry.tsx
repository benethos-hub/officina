import { useState } from "react";

import type { Point, Project } from "../api/types";
import { Unfold } from "../blocks/Unfold";
import { canChangeMemory } from "../live/memory";
import { usePoint } from "../live/points";
import { useMay } from "./access";
import { AboutPoint } from "./AboutPoint";
import { EntryForm } from "./EntryForm";
import { FoundBy } from "./FoundBy";
import { showHidden } from "./hidden";
import { KindOf } from "./kinds";
import "./memory.css";
import { knownOf, stepTo } from "./ofPoints";
import { Origin } from "./Origin";
import { usePersons } from "./persons";
import type { Persons } from "./persons";
import { StoryOf } from "./StoryOf";
import { UndoStep, WhatToDo } from "./WhatToDo";
import { sayWhenNeeded } from "./WhenNeeded";

interface Props {
  entry: Point;
  project: Project;
  /** How many characters all pinned entries of the project take together. */
  pinned: number;
  /** Open from the start. */
  open?: boolean;
}

/**
 * One entry of the memory. It opens to why it is there, how it got here and what can be
 * done with it.
 */
export function MemoryEntry({ open = false, ...props }: Props) {
  const { entry } = props;
  const persons = usePersons();
  return (
    <Unfold
      name={<KindOf kind={entry.kind} />}
      text={showHidden(entry.text)}
      line={sayWhenNeeded(entry.line)}
      about={sayWhy(entry, persons)}
      from={<Origin point={entry} />}
      mark={
        entry.pinned && entry.characters !== null
          ? `${entry.characters.toLocaleString()} characters`
          : undefined
      }
      open={open}
      onDemand
    >
      <Opened {...props} />
    </Unfold>
  );
}

/** Why no agent reads an entry that lost its place, was left out or is blocked. */
function sayWhy(entry: Point, { inside }: Persons): string | undefined {
  const { state } = entry;
  const step = stepTo(entry);
  const reason = step === undefined ? "" : showHidden(step.reason);
  if (step?.what === "replaced") return "Out of date: another one took its place.";
  if (state === "out_of_date") {
    // The server takes an offer back by itself and gives no reason.
    return `Out of date: ${reason === "" ? "a later run of its thread put it right." : reason}`;
  }
  if (state === "blocked") {
    const by = step?.by === "server" ? "the server" : inside(step?.by_user);
    return `Blocked by ${by}${reason === "" ? "." : `: ${reason}`}`;
  }
  if (state === "left_out" && reason !== "") return `Left out: ${reason}`;
  return undefined;
}

/** What there is to know about an entry. What it was made from is loaded first. */
function Opened({ entry, project, pinned }: Omit<Props, "open">) {
  const { data: whole } = usePoint(entry.id, project.id);
  const [changing, setChanging] = useState(false);
  const mayChange = useMay("own");
  const originals = whole?.originals ?? [];
  const known = knownOf([entry, ...originals], []);
  const canChange = mayChange && canChangeMemory(project);
  const against = whole?.entries ?? null;
  if (changing) {
    return (
      <EntryForm
        project={project}
        entry={entry}
        pinned={pinned}
        close={() => {
          setChanging(false);
        }}
      />
    );
  }
  // For an entry that is not in use a button below does the same.
  const canUndo = canChange && entry.state === "in_use";
  return (
    <>
      <AboutPoint
        point={entry}
        known={known}
        below={canChange && against !== null ? against : []}
        story={
          whole !== null && (
            <StoryOf point={entry} known={known} undo={canUndo && <UndoStep entry={entry} />} />
          )
        }
      >
        {entry.found_by !== null && (
          <FoundBy
            name="Marked by"
            who={entry.found_by}
            // The last one is of the agent that marked it, unless a clearing removed it.
            original={originals.findLast(({ level }) => level === "agent")?.id ?? null}
            removed={[entry, ...originals].some((one) => one.original_removed)}
            withThread
          />
        )}
      </AboutPoint>
      {canChange && (
        <WhatToDo
          entry={entry}
          against={against}
          project={project}
          pinned={pinned}
          change={() => {
            setChanging(true);
          }}
        />
      )}
    </>
  );
}
