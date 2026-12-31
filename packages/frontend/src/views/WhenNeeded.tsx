import { Input } from "../blocks/Form";
import { MAX_LINE } from "../live/memory";
import { showHidden } from "./hidden";

/** The line of a point in words: what a later agent needs it for. Undefined without one. */
export function sayWhenNeeded(line: string | null): string | undefined {
  return line === null || line === "" ? undefined : `When needed: ${showHidden(line)}`;
}

interface Props {
  value: string;
  change: (value: string) => void;
}

/** The field for that line. */
export function WhenNeeded({ value, change }: Props) {
  return (
    <Input
      label="When an agent needs it"
      value={value}
      change={change}
      maxLength={MAX_LINE}
      hint="An agent gets this line with its task and tells by it whether to read the entry, as in “Read before you change how a fee is rounded.” Without a line it gets the beginning of the text."
    />
  );
}
