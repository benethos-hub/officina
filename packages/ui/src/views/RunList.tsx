import { useRunsAlone } from "../live/runs";
import { runAddress } from "./address";
import { RunChip } from "./RunChip";
import { StartRun } from "./StartRun";
import { Time } from "./Time";

/** The runs that belong to no project. */
export function RunList() {
  const runs = useRunsAlone();
  return (
    <section>
      <div className="head">
        <div className="grow">
          <h1>Runs without a project</h1>
          <p className="lead">Single runs on the folder that the worker was started on.</p>
        </div>
      </div>
      <StartRun />
      {runs === null && <p className="lead">The runs are loading.</p>}
      {runs?.length === 0 && <p className="lead">No run has been started yet.</p>}
      {runs !== null && runs.length > 0 && (
        <ul className="card rows runs">
          {runs.map((run) => (
            <li key={run.id}>
              <a href={runAddress(run.id)}>
                <span className="title">{run.task}</span>
                <RunChip state={run.state} />
                <span className="meta">
                  <Time value={run.opened_at} />
                </span>
              </a>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
