import { Connection } from "./Connection";
import { useRuns } from "../live/runs";
import { StartRun } from "./StartRun";
import { Time } from "./Time";

export function RunList() {
  const { runs, connected } = useRuns();
  return (
    <section>
      <h2>Runs</h2>
      <StartRun />
      <Connection connected={connected} known={runs !== null} />
      {runs?.length === 0 && <p>No run has been started yet.</p>}
      {runs !== null && runs.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>Task</th>
              <th>State</th>
              <th>Opened</th>
            </tr>
          </thead>
          <tbody>
            {runs.map((run) => (
              <tr key={run.id}>
                <td className="task">
                  <a href={`#/runs/${run.id}`}>{run.task}</a>
                </td>
                <td>
                  <span className={`state ${run.state}`}>{run.state}</span>
                </td>
                <td>
                  <Time value={run.opened_at} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
