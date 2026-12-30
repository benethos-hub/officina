import { None, Page, Section, Sheet } from "../blocks/Page";
import { PageHead } from "../blocks/PageHead";
import { Row, Rows } from "../blocks/Rows";
import { useRunsAlone } from "../live/runs";
import { runAddress } from "./address";
import { RunChip } from "./RunChip";
import { shortOf } from "./short";
import { StartRun } from "./StartRun";
import { Time } from "./Time";

/** The runs that belong to no project, and the field to start one. */
export function RunList() {
  const runs = useRunsAlone();
  return (
    <Page>
      <PageHead
        title="Runs without a project"
        lead="Single runs on the folder that the worker was started on. The newest come first."
      />
      <Sheet slim>
        <Section title="Runs" bare>
          {runs === null && <None>The runs are loading.</None>}
          {runs?.length === 0 && <None>No run has been started yet.</None>}
          {runs !== null && runs.length > 0 && (
            <Rows label="Runs without a project">
              {runs.map((run) => (
                <Row
                  key={run.id}
                  href={runAddress(run.id)}
                  title={shortOf(run.task)}
                  state={<RunChip state={run.state} />}
                  when={<Time value={run.opened_at} />}
                />
              ))}
            </Rows>
          )}
        </Section>
      </Sheet>
      <StartRun />
    </Page>
  );
}
