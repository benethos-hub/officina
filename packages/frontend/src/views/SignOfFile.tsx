import { LetterSign } from "../blocks/LetterSign";
import type { ShownFile } from "../live/files";
import { colourOf } from "./fileKind";
import { endingOf } from "./fileName";

/** The sign of a file: the ending of its name in the colour of its kind. */
export function SignOfFile({ file }: { file: ShownFile }) {
  return <LetterSign letters={endingOf(file.name).toUpperCase()} colour={colourOf(file.kind)} />;
}
