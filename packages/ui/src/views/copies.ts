// What a page says of a file that is a copy of one in the repository.

import type { ProjectFile } from "../api/types";
import { showHidden } from "./hidden";

/** That the file in the repository stays, or nothing for a file that is no copy. */
export function sayWhatStays(file: ProjectFile): string {
  const path = file.copy_of ?? null;
  if (path === null) return "";
  return ` The file ${showHidden(path)} in the repository stays as it is.`;
}

/** That some files are copies and what this means, or nothing when none of them is. */
export function sayCopies(files: ProjectFile[]): string {
  const copies = files.filter((file) => (file.copy_of ?? null) !== null).length;
  if (copies === 0) return "";
  return copies === 1
    ? " One file is a copy from the repository. What you do with it changes nothing there."
    : " Some files are copies from the repository. What you do with them changes nothing there.";
}
