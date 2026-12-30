import { Fold } from "./Fold";
import "./longtext.css";

interface Props {
  text: string;
  /** The line that opens the whole of a long text, as "The whole task". */
  whole: string;
}

/**
 * A text that someone wrote and that can be long. Of a long one the first lines stand
 * there. A line below them opens the whole text in their place.
 */
export function LongText({ text, whole }: Props) {
  const lines = text.trim().split("\n");
  if (lines.length <= SHORT.lines && text.length <= SHORT.characters) return <>{text}</>;
  return (
    <div className="longtext">
      {/* One line more than are shown. So the last one says that something follows. */}
      <p className="first">{lines.slice(0, FIRST + 1).join("\n")}</p>
      <Fold summary={whole}>{text.trim()}</Fold>
    </div>
  );
}

/** Up to here a text is shown whole. A click should open more than a line or two. */
const SHORT = { lines: 10, characters: 800 };
/** How many lines are shown of a longer one. The style sheet cuts it there. */
const FIRST = 5;
