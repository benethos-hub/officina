import type { Point } from "../api/types";

interface Words {
  /** The word in front of a point. */
  name: string;
  means: string;
}

/** The kinds of points, in words that need no knowledge of the system. */
export const KINDS: Record<Point["kind"], Words> = {
  decision: {
    name: "Decision",
    means: "What was settled, and why.",
  },
  fact: { name: "Fact", means: "How something is." },
  convention: {
    name: "Convention",
    means: "How things are done in this project.",
  },
  warning: {
    name: "Warning",
    means: "What goes wrong easily.",
  },
  question: {
    name: "Open question",
    means: "What nobody knows yet.",
  },
  finding: {
    name: "Finding",
    means: "What is wrong or missing.",
  },
  note: {
    name: "Note",
    means: "What an agent wrote down for itself.",
  },
};

/** The kind in front of a point. A pointer on it gets to know what it means. */
export function KindOf({ kind }: { kind: Point["kind"] }) {
  return (
    <span className="kind" title={KINDS[kind].means}>
      {KINDS[kind].name}
    </span>
  );
}
