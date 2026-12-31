import { useState } from "react";
import type { ReactNode } from "react";

import type { ProjectInList } from "../api/types";
import { Button } from "../blocks/Button";
import { Chip, Count } from "../blocks/Chip";
import type { Look } from "../blocks/Chip";
import { Picks, SearchField } from "../blocks/Filters";
import { ButtonLink, Link } from "../blocks/Link";
import { LongList, useSoFar } from "../blocks/LongList";
import { None, Page, Section, Sheet } from "../blocks/Page";
import { PageHead } from "../blocks/PageHead";
import { Row, Rows, Tile, Tiles } from "../blocks/Rows";
import { useNewestChats } from "../live/chats";
import { useProjectList } from "../live/projects";
import { useRunsAlone } from "../live/runs";
import { isOnPoints, useWaiting } from "../live/waiting";
import type { Waiting } from "../live/waiting";
import {
  NEW_CHAT,
  NEW_PROJECT,
  OVERVIEW,
  RUNS,
  WAITING,
  projectAddress,
  runAddress,
} from "./address";
import { RecentChats } from "./Chats";
import { EnterProject } from "./EnterProject";
import { LastAct } from "./LastAct";
import { RunChip } from "./RunChip";
import { shortOf } from "./short";
import { sayStanding } from "./standing";
import { Time } from "./Time";
import { WaitingEntry, nameOf } from "./WaitingEntry";

/** How much of a list the overview shows. The page of the list shows all. */
const FIRST = 3;

type State = "all" | ProjectInList["standing"];

/**
 * The first page: what waits for a person, every project with how it stands, and
 * the newest runs without a project.
 */
export function Overview({ entering: fromStart }: { entering: boolean }) {
  const [entering, setEntering] = useState(fromStart);
  const { waiting, complete } = useWaiting();
  // A server of an earlier version knows no chats.
  const withChats = useNewestChats() !== null;
  return (
    <Page>
      <PageHead title="Overview">
        <Button
          aria-expanded={entering}
          onClick={() => {
            // The address of the form would open it again on the way back.
            if (window.location.hash === NEW_PROJECT) {
              window.history.replaceState(null, "", OVERVIEW);
            }
            setEntering(!entering);
          }}
        >
          New project
        </Button>
        {withChats && (
          <ButtonLink main href={NEW_CHAT}>
            New chat
          </ButtonLink>
        )}
      </PageHead>
      <Sheet>
        {entering && (
          <div className="alone">
            <EnterProject />
          </div>
        )}
        <Section
          title="Waiting for you"
          mark={waiting.length > 0 ? <Count of={waiting.length} look="wait" /> : undefined}
          tools={
            waiting.length > FIRST && (
              <Link href={WAITING}>Show all {waiting.length}</Link>
            )
          }
        >
          <LastAct />
          {waiting.length === 0 && (
            <None>{complete ? "Nothing waits for you." : "The list is loading."}</None>
          )}
          {waiting.slice(0, FIRST).map((one) => (
            <WaitingEntry key={nameOf(one)} one={one} short />
          ))}
        </Section>
        <Projects waiting={waiting} />
        <RecentChats />
        <RunsAlone />
      </Sheet>
    </Page>
  );
}

/** Every project as a tile. The server filters and counts, and the page shows them in parts. */
function Projects({ waiting }: { waiting: Waiting[] }) {
  const [words, setWords] = useState("");
  const [state, setState] = useState<State>("all");
  const text = words.trim();
  const list = useProjectList(state === "all" ? null : state, text);
  const counts = list?.by_state;
  const all = list?.projects.length ?? null;
  const soFar = useSoFar({ filter: `${state} ${text}`, all });
  const shown = list?.projects.slice(0, soFar.most) ?? [];
  // Without a project there is nothing to filter.
  const some =
    counts !== undefined && (text !== "" || counts.every > 0 || counts.archived > 0);
  return (
    <Section
      title="Projects"
      tools={
        some && (
          <>
            <SearchField label="Find a project" words={words} change={setWords} />
            <Picks
              label="State"
              choices={[
                { value: "all", label: "All", count: counts.every },
                { value: "needs_person", label: "Needs you", count: counts.needs_person },
                { value: "working", label: "Working", count: counts.working },
                { value: "at_rest", label: "At rest", count: counts.at_rest },
                // The archive has a filter once something is in it.
                ...(counts.archived > 0 || state === "archived"
                  ? [{ value: "archived", label: "Archived", count: counts.archived } as const]
                  : []),
              ]}
              picked={state}
              pick={setState}
            />
          </>
        )
      }
    >
      {list === null && <None>The projects are loading.</None>}
      {list?.projects.length === 0 && (
        <None>{some ? "No project fits." : "There is no project yet."}</None>
      )}
      <LongList soFar={soFar} shown={shown.length} of={all ?? 0}>
        <Tiles>
          {shown.map((project) => (
            <Tile
              key={project.id}
              href={projectAddress(project.id)}
              title={project.name}
              state={<StateChip standing={project.standing} />}
              about={project.description === "" ? undefined : project.description}
              foot={footOf(project, waiting)}
              quiet={project.standing === "archived"}
            />
          ))}
        </Tiles>
      </LongList>
    </Section>
  );
}

const STATES: Record<ProjectInList["standing"], [Look, string]> = {
  needs_person: ["wait", "needs you"],
  working: ["run", "working"],
  at_rest: ["idle", "at rest"],
  archived: ["idle", "archived"],
};

/** How a project stands, as the server says it. What needs a person comes first. */
function StateChip({ standing }: { standing: ProjectInList["standing"] }) {
  const [look, words] = STATES[standing];
  return <Chip look={look}>{words}</Chip>;
}

/** The last line of a tile: what goes on in the project, or when it last worked. */
function footOf(project: ProjectInList, waiting: Waiting[]): ReactNode {
  if (project.archived_at !== null) {
    return (
      <>
        In the archive since <Time value={project.archived_at} />
      </>
    );
  }
  return (
    <>
      {activityOf(project, waiting)}
      {project.threads_outside > 0 && (
        <>
          <br />
          {sayOutside(project.threads_outside)}
        </>
      )}
      {project.archive_full === true && (
        <>
          <br />
          The archive of its memory is full
        </>
      )}
    </>
  );
}

function activityOf(project: ProjectInList, everywhere: Waiting[]): ReactNode {
  // The server counts each point. The points of a thread are one question to a person, and
  // the bar counts them as one too.
  const onPoints = everywhere.filter(isOnPoints).filter((one) => one.project_id === project.id);
  const waiting =
    project.questions_waiting +
    project.commands_waiting +
    (project.lines_waiting ?? 0) +
    onPoints.length;
  const working = project.runs_working;
  if (waiting > 0 || working > 0) return sayStanding({ waiting, working });
  if (project.last_run_at === null) return "No work yet";
  return (
    <>
      Last work <Time value={project.last_run_at} />
    </>
  );
}

/** How many results the server did not bring in. A person can have done it by hand. */
function sayOutside(count: number): string {
  return `${String(count)} ${count === 1 ? "result" : "results"} not brought in by the server`;
}

/** The newest runs that belong to no project. Without one the part is left out. */
function RunsAlone() {
  const runs = useRunsAlone() ?? [];
  if (runs.length === 0) return null;
  return (
    <Section title="Runs without a project" tools={<Link href={RUNS}>All runs</Link>}>
      <Rows label="The newest runs without a project">
        {runs.slice(0, FIRST).map((run) => (
          <Row
            key={run.id}
            href={runAddress(run.id)}
            title={shortOf(run.task)}
            state={<RunChip state={run.state} />}
            when={<Time value={run.opened_at} />}
          />
        ))}
      </Rows>
    </Section>
  );
}
