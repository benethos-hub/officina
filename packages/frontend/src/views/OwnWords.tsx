import { useState } from "react";

import type { Point } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Area, Form, Input, Select } from "../blocks/Form";
import { MAX_POINT, MAX_REASON } from "../live/memory";
import { KINDS, kindsToPick } from "./kinds";
import "./memory.css";
import { WhenNeeded } from "./WhenNeeded";

/** The words of a person, and why they decide so. */
type Words = Pick<Point, "kind" | "text" | "line" | "reason">;

interface Props {
  /** The point that a person decides on. */
  point: Pick<Point, "kind" | "text" | "line">;
  /** What follows for the entries that the point speaks against. */
  follows: string;
  busy: boolean;
  keep: (words: Words) => void;
  cancel: () => void;
}

/**
 * The answer to a question about a point in words of a person. What stands here is the
 * entry from then on. No model words it anew.
 */
export function OwnWords({ point, follows, busy, keep, cancel }: Props) {
  const [kind, setKind] = useState(point.kind);
  const [text, setText] = useState(point.text);
  const [line, setLine] = useState(point.line);
  const [reason, setReason] = useState("");
  const kinds = kindsToPick(point.kind);
  return (
    <Form
      label="The entry in your words"
      send={() => {
        keep({ kind, text: text.trim(), line: line.trim(), reason: reason.trim() });
      }}
    >
      <h4>The entry in your words</h4>
      <Select
        label="Kind"
        hint={KINDS[kind].means}
        value={kind}
        change={(value) => {
          setKind(kinds.find((one) => one === value) ?? point.kind);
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
      />
      <WhenNeeded value={line} change={setLine} />
      <Input
        label="Why you decide so"
        value={reason}
        change={setReason}
        maxLength={MAX_REASON}
        hint="It stands in the story of the entry. You can leave it out."
      />
      <Buttons>
        <Button look="main" type="submit" disabled={busy || text.trim() === ""}>
          Write the entry
        </Button>
        <Button onClick={cancel}>Cancel</Button>
      </Buttons>
      <p className="hint">It holds at once, word for word as you write it{follows}.</p>
    </Form>
  );
}
