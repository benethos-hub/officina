import type { ProjectFile } from "../api/types";
import { LetterSign } from "../blocks/LetterSign";
import { colourOf } from "./fileKind";
import { endingOf } from "./fileName";

/** The sign of a file: the ending of its name in the colour of its kind. */
export function SignOfFile({ file }: { file: ProjectFile }) {
  return <LetterSign letters={endingOf(file.name).toUpperCase()} colour={colourOf(file.kind)} />;
}
