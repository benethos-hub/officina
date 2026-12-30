import { Fold } from "./Fold";
import "./longtext.css";

interface Props {
  text: string;
  /** The line that opens the whole of a long text, as "The whole task". */
  whole: string;
  /** The text is code, as a command. */
  code?: boolean;
}

/**
 * A text that someone wrote and that can be long. Of a long one the first lines stand
 * there. A line below them opens the whole text in their place.
 */
export function LongText({ text, whole, code = false }: Props) {
  const shown = code ? <pre>{text}</pre> : text;
  const lines = text.trim().split("\n");
  if (lines.length <= SHORT.lines && text.length <= SHORT.characters) return <>{shown}</>;
  const Part = code ? "pre" : "p";
  return (
    <div className="longtext">
      <Part className="first">
        {/* One line more than are shown. So the last one says that something follows. */}
        <span>{lines.slice(0, FIRST + 1).join("\n")}</span>
      </Part>
      <Fold summary={whole}>{shown}</Fold>
    </div>
  );
}

/** Up to here a text is shown whole. A click should open more than a line or two. */
const SHORT = { lines: 10, characters: 800 };
/** How many lines are shown of a longer one. The style sheet cuts it there. */
const FIRST = 5;
