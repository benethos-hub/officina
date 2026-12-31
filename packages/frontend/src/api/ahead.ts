// The form of what the server is to give for a fold that a person asked for. The
// description of the API does not hold it yet. The pages are built on this form first.
// When the description holds it, the type comes from schema.ts as the others do, and
// this file goes.

import type { RunOfThread } from "./types";

/**
 * A run of a console that sums up its older runs says what a person asked it to keep. A
 * server that folds on a wish names `keep` with every run, and null where there is none.
 */
export type RunWithKeep = RunOfThread & { keep?: string | null };
