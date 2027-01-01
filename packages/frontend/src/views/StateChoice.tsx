import { useState } from "react";
import type { ReactNode } from "react";

import type { RepositoryPack as Pack, StatesToChoose, WantedState } from "../api/repositoryPack";
import { Button, Buttons } from "../blocks/Button";
import { Form, Input, Select } from "../blocks/Form";
import { showHidden } from "./hidden";
import { Time } from "./Time";

/** The choices that are no branch and no tag. */
const START = "start";
const COMMIT = "commit";

interface Props {
  /** The newest pack, or null when there is none. */
  pack: Pack | null;
  sending: boolean;
  /** Have this state packed. Null is the one at which a new thread would start. */
  send: (wanted: WantedState | null) => void;
  /** The button for the download. It stands beside the one of the pack. */
  children: ReactNode;
}

/**
 * The state of the repository that a worker packs: where a new thread would start, a branch,
 * a tag or a commit. It begins with the state of the pack that is there.
 */
export function StateChoice({ pack, sending, send, children }: Props) {
  const states = pack?.states ?? null;
  const packed = pack?.wanted ?? null;
  const [picked, setPicked] = useState(() => choiceOf(packed));
  const [hash, setHash] = useState(packed?.kind === "commit" ? packed.name : "");
  const groups = [
    { label: "Branches", choices: optionsOf("branch", states?.branches ?? []) },
    { label: "Tags", choices: optionsOf("tag", states?.tags ?? []) },
  ];
  // A new list can lack what was picked before.
  const known =
    picked === COMMIT ||
    groups.some(({ choices }) => choices.some(([choice]) => choice === picked));
  const choice = known ? picked : START;
  const wanted = stateOf(choice, hash);
  const same = pack !== null && wanted?.kind === packed?.kind && wanted?.name === packed?.name;

  return (
    <Form
      label="Pack a state"
      alwaysThere
      send={() => {
        send(wanted);
      }}
    >
      <Select
        label="State to pack"
        hint={<Known states={states} />}
        value={choice}
        change={setPicked}
        choices={[
          [START, "where a new thread starts"],
          [COMMIT, "a commit by its hash"],
        ]}
        groups={groups}
      />
      {choice === COMMIT && (
        <Input
          label="Hash of the commit"
          hint="The whole hash, or at least its first 7 characters."
          value={hash}
          change={(words) => {
            setHash(words.trim().toLowerCase());
          }}
          required
          pattern="[0-9a-f]{7,64}"
          title="7 to 64 characters, the digits 0 to 9 and the letters a to f"
          autoComplete="off"
          spellCheck={false}
          short
        />
      )}
      {pack?.state === "ready" && !same && (
        <p className="hint">
          The download gives the state that is shown. Pack the one that you chose to get it.
        </p>
      )}
      <Buttons>
        {children}
        <Button small type="submit" disabled={sending}>
          {sayPack(pack, same || (pack === null && wanted === null))}
        </Button>
      </Buttons>
    </Form>
  );
}

/** What the button does. Another state than the one that is shown gets words of its own. */
function sayPack(pack: Pack | null, same: boolean): string {
  if (!same) return "Pack this state";
  return pack === null ? "Pack the repository" : "Pack the repository again";
}

/** How old the list of the branches and the tags is, and what it does not name. */
function Known({ states }: { states: StatesToChoose | null }) {
  if (states === null) {
    return <>The branches and the tags stand here once a worker has packed the repository.</>;
  }
  const missing = [
    sayMore(states.more_branches, "branch", "branches"),
    sayMore(states.more_tags, "tag", "tags"),
  ].filter((words) => words !== null);
  return (
    <>
      The branches and the tags are those of <Time value={states.told_at} />. Each pack brings
      a new list.
      {missing.length > 0 &&
        ` It does not name ${missing.join(" and ")}. Their commits can be packed by their hash.`}
    </>
  );
}

function sayMore(count: number, one: string, many: string): string | null {
  if (count === 0) return null;
  return `${count.toLocaleString()} more ${count === 1 ? one : many}`;
}

function optionsOf(kind: "branch" | "tag", named: { name: string }[]) {
  return named.map(({ name }) => [choiceOf({ kind, name }), showHidden(name)] as const);
}

/** The value of a choice. A branch and a tag can have the same name. */
function choiceOf(wanted: WantedState | null): string {
  if (wanted === null) return START;
  return wanted.kind === "commit" ? COMMIT : `${wanted.kind} ${wanted.name}`;
}

function stateOf(choice: string, hash: string): WantedState | null {
  if (choice === START) return null;
  if (choice === COMMIT) return { kind: "commit", name: hash };
  const kind = choice.startsWith("tag ") ? "tag" : "branch";
  return { kind, name: choice.slice(kind.length + 1) };
}
