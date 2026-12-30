// Where the files of a project lie, in words.

import type { FilePlace } from "../api/types";

/** The places for the files of a project, each with its words. */
export const PLACES: (readonly [FilePlace, string])[] = [
  ["server", "at the server"],
  ["disk", "on a disk of the workers"],
];

/** What each place means for a person. */
export const ON_PLACES =
  "At the server a person adds files and loads them in the web interface. On a disk they lie in a folder of the workers, and the web interface lists what agents saved there.";
