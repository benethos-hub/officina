import type { Text } from "../api/types";
import { Fold } from "../blocks/Fold";
import type { ToolReturned } from "../live/events";
import { showHidden } from "./hidden";

interface Props {
  text: Text;
  /** Show the characters that nobody sees. */
  hidden?: boolean;
  /** The words under which a long text is folded. Without them it is shown whole. */
  fold?: string;
}

/** A text of a run, as it is. It says when its end is missing. */
export function Block({ text, hidden = false, fold }: Props) {
  const shown = (
    <>
      <pre>{hidden ? showHidden(text.text) : text.text}</pre>
      {text.cut && <Cut />}
    </>
  );
  if (fold === undefined || !isLong(text.text)) return shown;
  return <Fold summary={fold}>{shown}</Fold>;
}

export function Cut() {
  return <p className="cut">The end of this text was cut off.</p>;
}

/** What a tool gave back. */
export function Result({ event }: { event: ToolReturned }) {
  const { succeeded, result } = event.data;
  const words = succeeded ? "Result" : "The call failed";
  if (isLong(result.text)) {
    // What went wrong is shown without a click.
    return (
      <Fold summary={withLines(words, result.text)} open={!succeeded}>
        <Block text={result} />
      </Fold>
    );
  }
  return (
    <div className="result">
      <p>{words}</p>
      <Block text={result} />
    </div>
  );
}

/** From here on a text is folded: more lines or more characters than these. */
const LONG = { lines: 6, characters: 400 };

export function isLong(text: string): boolean {
  return text.length > LONG.characters || text.split("\n").length > LONG.lines;
}

/** A title with the number of lines below it. A single line can be long, so it is not counted. */
export function withLines(title: string, text: string): string {
  const lines = text.trimEnd().split("\n").length;
  return lines === 1 ? title : `${title}, ${String(lines)} lines`;
}
