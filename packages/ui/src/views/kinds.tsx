import type { Point } from "../api/types";

interface Words {
  /** The word in front of a point. */
  name: string;
  /** With its article, as in "marked a warning". */
  one: string;
  /** For several, as in "the warnings of its thread". */
  many: string;
  means: string;
}

/** The kinds of points, in words that need no knowledge of the system. */
export const KINDS: Record<Point["kind"], Words> = {
  decision: {
    name: "Decision",
    one: "a decision",
    many: "decisions",
    means: "What was settled, and why.",
  },
  fact: { name: "Fact", one: "a fact", many: "facts", means: "How something is." },
  convention: {
    name: "Convention",
    one: "a convention",
    many: "conventions",
    means: "How things are done in this project.",
  },
  warning: {
    name: "Warning",
    one: "a warning",
    many: "warnings",
    means: "What goes wrong easily.",
  },
  question: {
    name: "Open question",
    one: "an open question",
    many: "open questions",
    means: "What nobody knows yet.",
  },
  finding: {
    name: "Finding",
    one: "a finding",
    many: "findings",
    means: "What is wrong or missing.",
  },
  note: {
    name: "Note",
    one: "a note",
    many: "notes",
    means: "What an agent wrote down for itself.",
  },
};

/**
 * The kinds that an entry of a project gets. A note stays with its agent. An open question
 * is in use no more, but a stored point can be one.
 */
export const IN_MEMORY = [
  "decision",
  "convention",
  "fact",
  "warning",
  "finding",
] as const satisfies Point["kind"][];

/** The kinds to choose from. The one that is there already stays among them. */
export function kindsToPick<Kind extends Point["kind"]>(there: Kind | null) {
  const kinds: (Kind | (typeof IN_MEMORY)[number])[] = [...IN_MEMORY];
  return there === null || kinds.includes(there) ? kinds : [...kinds, there];
}

/** The kind in front of a point. A pointer on it gets to know what it means. */
export function KindOf({ kind }: { kind: Point["kind"] }) {
  return (
    <span className="kind" title={KINDS[kind].means}>
      {KINDS[kind].name}
    </span>
  );
}
