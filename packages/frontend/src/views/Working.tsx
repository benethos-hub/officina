import { useState } from "react";

import type { Run } from "../api/types";
import { Chip } from "../blocks/Chip";
import { Picks } from "../blocks/Filters";
import { Loading } from "../blocks/Loading";
import { LongList, useSoFar } from "../blocks/LongList";
import { None, Page, Section, Sheet, Tools } from "../blocks/Page";
import { PageHead } from "../blocks/PageHead";
import { Row, Rows } from "../blocks/Rows";
import { useLoadedRunsAtWork } from "../live/runs";
import { useAsked, usePauses } from "../live/waiting";
import { runAddress } from "./address";
import { useChoiceOf } from "./persons";
import { RunChip } from "./RunChip";
import { Time } from "./Time";

type State = "all" | "running" | "asks";

/** A run is known by the title of its thread. */
function nameOf(run: Run): string {
  return `${run.thread}, run ${String(run.place)}`;
}

/**
 * The runs that work now or begin next, in all projects.
 *
 * The filters work on what the page has loaded, which is all of them. The page shows
 * them in parts.
 */
export function Working() {
  const { data: loaded, unknown } = useLoadedRunsAtWork();
  const runs = loaded ?? [];
  const choice = useChoiceOf();
  const asking = new Set(useAsked().map((one) => one.run_id));
  const paused = new Set(usePauses().map((one) => one.run_id));
  const needsPerson = (run: Run) => asking.has(run.id) || paused.has(run.id);
  const [state, setState] = useState<State>("all");
  const asks = runs.filter(needsPerson);
  const fitting = runs.filter(
    (run) => state === "all" || (state === "asks") === needsPerson(run),
  );
  const soFar = useSoFar({ filter: state, all: loaded === null ? null : fitting.length });
  const shown = fitting.slice(0, soFar.most);
  return (
    <Page>
      <PageHead
        title="Working now"
        lead="The runs that are at work or begin next, in all projects. A run that asks or is paused stands still until you act."
      />
      {runs.length > 0 && (
        <Tools>
          <Picks
            label="State"
            choices={[
              { value: "all", label: "All", count: runs.length },
              { value: "running", label: "Running", count: runs.length - asks.length },
              { value: "asks", label: "Waiting for you", count: asks.length },
            ]}
            picked={state}
            pick={setState}
          />
        </Tools>
      )}
      <Sheet>
        <Section title="Runs at work" bare>
          <Loading unknown={unknown}>{loaded === null && "The runs are loading."}</Loading>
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
                    about={run.project == null ? "A chat" : choice(run.project_id, run.project)}
                    state={
                      asking.has(run.id) ? (
                        <Chip look="wait">asks</Chip>
                      ) : paused.has(run.id) ? (
                        <Chip look="wait">paused</Chip>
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
