import type { ProjectFile } from "../api/types";
import { sayKind } from "./fileKind";
import { saySize } from "./size";

interface More {
  /** Say the version also when it is the first one. */
  everyVersion?: boolean;
  /** Words behind the others. */
  behind?: string | null;
}

/** A line about a version of a file: "Word document, 43 kB, version 2". */
export function sayAbout(file: ProjectFile, more: More = {}): string {
  const { everyVersion = false, behind = null } = more;
  const words = [
    sayKind(file.kind),
    saySize(file.size),
    everyVersion || file.version > 1 ? `version ${String(file.version)}` : null,
    behind,
  ];
  const said = words.filter((word) => word !== null).join(", ");
  return said.charAt(0).toUpperCase() + said.slice(1);
}
