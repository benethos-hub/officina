import { useState } from "react";

import type { Point, Project } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Area, Check, Form, Input, Select } from "../blocks/Form";
import { Link } from "../blocks/Link";
import { MAX_POINT, MAX_REASON, changeEntry, writeEntry } from "../live/memory";
import { useActing } from "./acting";
import { instructionsAddress } from "./address";
import { KINDS, kindsToPick } from "./kinds";
import "./memory.css";
import { sayPoint } from "./sayPoint";
import { WhenNeeded } from "./WhenNeeded";

interface Props {
  project: Project;
  /** The entry to change. Without one a new entry is written. */
  entry?: Point;
  /** How many characters all pinned entries take together. */
  pinned: number;
  /** Close the form. */
  close: () => void;
}

/** The fields to write an entry by hand or to change the words of one. */
export function EntryForm({ project, entry, pinned: used, close }: Props) {
  const [kind, setKind] = useState<Point["kind"]>(entry?.kind ?? "decision");
  const [text, setText] = useState(entry?.text ?? "");
  const [line, setLine] = useState(entry?.line ?? "");
  const [reason, setReason] = useState(entry?.reason ?? "");
  const [pinned, setPinned] = useState(false);
  const kinds = kindsToPick(entry?.kind ?? null);
  const { busy, failed, act } = useActing(entry ?? project);
  const most = project.pinned_size ?? 0;
  const words = { kind, text: text.trim(), line: line.trim(), reason: reason.trim() };
  const isNew = entry === undefined;
  // The server notes nothing then, and an undo would take back what was done before.
  const isSame =
    !isNew &&
    words.kind === entry.kind &&
    words.text === entry.text &&
    words.line === entry.line &&
    words.reason === entry.reason;

  function keep() {
    act(async () => {
      const number = isNew ? await writeEntry(project.id, { ...words, pinned }) : entry.id;
      if (!isNew) await changeEntry(number, words);
      close();
      return { words: `${isNew ? "Written" : "Changed"}. ${sayPoint(words)}`, points: [number] };
    });
  }

  return (
    <Form label={isNew ? "A new entry" : "Change the entry"} send={keep}>
      <Select
        label="Kind"
        hint={KINDS[kind].means}
        value={kind}
        change={(value) => {
          setKind(kinds.find((one) => one === value) ?? kind);
        }}
        choices={kinds.map((one) => [one, KINDS[one].name] as const)}
      />
      <Area
        label="What the agents should know"
        value={text}
        change={setText}
        rows={3}
        required
        maxLength={MAX_POINT}
        hint={
          entry?.pinned === true
            ? `It is pinned. All pinned entries together ${sayUsed(used, most)}.`
            : undefined
        }
      />
      <WhenNeeded value={line} change={setLine} />
      <Input
        label="Why it matters"
        value={reason}
        change={setReason}
        maxLength={MAX_REASON}
        hint="An agent that knows the reason can tell when it no longer holds."
      />
      {isNew && (
        <Check
          label="It goes along with every task"
          hint={`Pinned entries together ${sayUsed(used, most)}.`}
          checked={pinned}
          disabled={used >= most}
          change={setPinned}
        />
      )}
      <Buttons>
        <Button
          look="main"
          small={!isNew}
          type="submit"
          disabled={busy || isSame || words.text === ""}
        >
          {isNew ? "Write the entry" : "Keep the words"}
        </Button>
        <Button small={!isNew} onClick={close}>
          Cancel
        </Button>
      </Buttons>
      {failed !== null && <p role="alert">{failed}</p>}
      {isNew && (
        <p className="hint">
          An entry informs the agents. What they have to do stands in the{" "}
          <Link href={instructionsAddress(project.id)}>instructions of the project</Link>.
        </p>
      )}
    </Form>
  );
}

function sayUsed(used: number, most: number): string {
  return `take ${used.toLocaleString()} of ${most.toLocaleString()} characters`;
}
