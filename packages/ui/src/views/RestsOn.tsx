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

/** An agent can add words to a name: "report.py: the sum" or "41c09ab Add the sum". */
const WITH_WORDS = {
  file: /^(.+?)(: .+)$/s,
  commit: /^([0-9a-f]{7,40})(\W.+)$/s,
};

function One({ sort, text }: Piece) {
  const said = showHidden(text);
  if (sort === "words") return `"${said}"`;
  if (sort === "run") return `run ${said.replace(/^run /i, "")}`;
  const [, name = said, words = ""] = WITH_WORDS[sort].exec(said) ?? [];
  return (
    <>
      the {sort} <code className="branch">{name}</code>
      {words}
    </>
  );
}
