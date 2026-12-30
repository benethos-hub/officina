import type { Run, SkillLoad } from "../api/types";
import { Link } from "../blocks/Link";
import { useRun } from "../live/runs";
import { runAddress } from "./address";
import "./memory.css";
import { sayNeeds } from "./needs";
import { Time } from "./Time";

interface Props {
  load: SkillLoad;
  /** The project whose settings are open. The load can be one of another project. */
  projectId: string;
}

/** How it went when an agent loaded a skill last, in any project. */
export function NewestLoad({ load, projectId }: Props) {
  const run = useRun(load.run_id);
  const lacked = load.missing === null ? null : sayNeeds(load.missing);
  return (
    <>
      {load.loaded ? "It was loaded in " : "It could not be loaded in "}
      <Link href={runAddress(load.run_id)}>{run === null ? "this run" : nameOf(run)}</Link>
      {run?.project != null && run.project_id !== projectId && ` in the project ${run.project}`}
      , <Time value={load.time} />
      {lacked !== null && (
        <p className="because">{`The image for commands lacked ${lacked}.`}</p>
      )}
      {!load.loaded && lacked === null && (
        <p className="because">The timeline of the run says why.</p>
      )}
    </>
  );
}

function nameOf({ thread, place }: Run): string {
  if (thread === null || place === null) return "a run without a project";
  return `run ${String(place)} of ${thread}`;
}
