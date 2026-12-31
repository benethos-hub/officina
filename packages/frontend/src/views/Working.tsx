import { useState } from "react";

import type { Run } from "../api/types";
import { Chip } from "../blocks/Chip";
import { Picks } from "../blocks/Filters";
import { LongList, useSoFar } from "../blocks/LongList";
import { None, Page, Section, Sheet, Tools } from "../blocks/Page";
import { PageHead } from "../blocks/PageHead";
import { Row, Rows } from "../blocks/Rows";
import { useRunsAtWork } from "../live/runs";
import { useAsked } from "../live/waiting";
import { runAddress } from "./address";
import { RunChip } from "./RunChip";
import { shortOf } from "./short";
import { Time } from "./Time";

type State = "all" | "running" | "asks";

/** A run of a thread is known by the title of the thread, another by its task. */
function nameOf(run: Run): string {
  if (run.thread === null) return shortOf(run.task);
  return run.place === null ? run.thread : `${run.thread}, run ${String(run.place)}`;
}

/**
 * The runs that work now or begin next, in all projects.
 *
 * The filters work on what the page has loaded, which is all of them. The page shows
 * them in parts.
 */
export function Working() {
  const loaded = useRunsAtWork();
  const runs = loaded ?? [];
  const asking = new Set(useAsked().map((one) => one.run_id));
  const [state, setState] = useState<State>("all");
  const asks = runs.filter((run) => asking.has(run.id));
  const fitting = runs.filter(
    (run) => state === "all" || (state === "asks") === asking.has(run.id),
  );
  const soFar = useSoFar({ filter: state, all: loaded === null ? null : fitting.length });
  const shown = fitting.slice(0, soFar.most);
  return (
    <Page>
      <PageHead
        title="Working now"
        lead="The runs that are at work or begin next, in all projects. A run that asks stands still until it has its answer."
      />
      {runs.length > 0 && (
        <Tools>
          <Picks
            label="State"
            choices={[
              { value: "all", label: "All", count: runs.length },
              { value: "running", label: "Running", count: runs.length - asks.length },
              { value: "asks", label: "Asks", count: asks.length },
            ]}
            picked={state}
            pick={setState}
          />
        </Tools>
      )}
      <Sheet>
        <Section title="Runs at work" bare>
          {loaded === null && <None>The runs are loading.</None>}
          {loaded?.length === 0 && <None>No run is at work.</None>}
          {runs.length > 0 && shown.length === 0 && (
            <None>No run of this kind is at work.</None>
          )}
          {shown.length > 0 && (
            <LongList soFar={soFar} shown={shown.length} of={fitting.length}>
              <Rows label="Runs at work">
                {shown.map((run) => (
                  <Row
                    key={run.id}
                    href={runAddress(run.id)}
                    title={nameOf(run)}
                    about={run.project ?? (run.thread_id === null ? "Without a project" : "A chat")}
                    state={
                      asking.has(run.id) ? (
                        <Chip look="wait">asks</Chip>
                      ) : (
                        <RunChip state={run.state} />
                      )
                    }
                    when={
                      <>
                        since <Time value={run.opened_at} />
                      </>
                    }
                  />
                ))}
              </Rows>
            </LongList>
          )}
        </Section>
      </Sheet>
    </Page>
  );
}
