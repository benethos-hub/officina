/** The most characters of a task where it stands as a title. */
const MOST = 80;

/** The start of a task: its first line, cut where it gets long. */
export function shortOf(task: string): string {
  const [line = ""] = task.trim().split("\n");
  return line.length > MOST ? `${line.slice(0, MOST)}...` : line;
}
