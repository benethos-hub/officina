import type { Point } from "../api/types";
import { showHidden } from "./hidden";
import "./memory.css";

type Piece = Point["evidence"][number];

/** What a point rests on, for a person who wants to look for themselves. */
export function RestsOn({ evidence }: { evidence: Piece[] }) {
  return evidence.map((piece, index) => (
    <span key={index} className="piece">
      <One {...piece} />
    </span>
  ));
}

/**
 * The name of a thing, and the words that an agent can add to it: "report.py: the sum",
 * "report.py:12-14 adds it", "41c09ab Add the sum" or "run 2".
 */
const NAMED = {
  // The name of a file can hold a blank. It ends behind its ending and the lines, before a
  // colon or before a remark in brackets.
  file: /^(.+?)((?<=\.[a-z]\w*(?::[\d,-]+)?)[,;]?\s.*|: .*| \([^)]*\)(?![\w.]).*)?$/is,
  commit: /^([0-9a-f]{7,40}(?!\w)|\S+$)(.*)$/s,
  run: /^(?:run )?(\d+|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})($|[:,].*)$/is,
};

function One({ sort, text }: Piece) {
  const said = showHidden(text);
  if (sort === "words") return `"${said}"`;
  const [, name, words = ""] = NAMED[sort].exec(said) ?? [];
  // An agent can also say what it ran or saw. That speaks for itself.
  if (name === undefined) return said;
  if (sort === "run") return `run ${name}${words}`;
  return (
    <>
      the {sort} <code className="branch">{name}</code>
      {words}
    </>
  );
}
