import type { Point } from "../api/types";
import { Link } from "../blocks/Link";
import { isNote } from "../live/notes";
import { entryAddress, pointAddress, pointOfThread } from "./address";

/** A way to the page where a point stands: that of its run, its thread or its own. */
export function LinkToPoint({ point }: { point: Point }) {
  const { id, level, project_id: project, thread_id: thread, agent } = point;
  if (level === "project" && project !== null) {
    return <LinkToEntry projectId={project} number={id} />;
  }
  if (isNote(point) && project !== null) return <LinkToNote projectId={project} number={id} />;
  const words = `point ${String(id)}`;
  if (level === "thread" && thread !== null) {
    return <Link href={pointOfThread(thread, id)}>{words}</Link>;
  }
  return agent === null ? words : <Link href={pointAddress(agent.run_id, id)}>{words}</Link>;
}

interface Props {
  projectId: string;
  number: number;
}

/** The same for an entry of which a page knows the number alone. */
export function LinkToEntry({ projectId, number }: Props) {
  return <Link href={entryAddress(projectId, number)}>{`entry ${String(number)}`}</Link>;
}

/** The same for a note of the coordinator. */
export function LinkToNote({ projectId, number }: Props) {
  return <Link href={entryAddress(projectId, number)}>{`note ${String(number)}`}</Link>;
}
