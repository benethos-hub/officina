import type { ProjectFile } from "../api/types";

/**
 * The newest version of each file, in the order in which they were saved. A name can come
 * more than once, as when two threads of one turn saved it.
 */
export function newestOfEach(files: ProjectFile[]): ProjectFile[] {
  const newest = new Map<string, ProjectFile>();
  for (const file of files) {
    const other = newest.get(file.name);
    if (other === undefined || other.version < file.version) newest.set(file.name, file);
  }
  return [...newest.values()].sort((one, other) => timeOf(one) - timeOf(other));
}

function timeOf({ saved_at }: ProjectFile): number {
  return new Date(saved_at).getTime();
}
