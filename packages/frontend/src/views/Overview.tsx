import { useState } from "react";
import type { ReactNode } from "react";

import type { ProjectInList } from "../api/types";
import { Button } from "../blocks/Button";
import { Chip, Count } from "../blocks/Chip";
import type { Look } from "../blocks/Chip";
import { Picks, SearchField } from "../blocks/Filters";
import { ButtonLink, Link } from "../blocks/Link";
import { Loading } from "../blocks/Loading";
import { LongList, useSoFar } from "../blocks/LongList";
import { None, Page, Section, Sheet } from "../blocks/Page";
import { PageHead } from "../blocks/PageHead";
import { Tile, Tiles } from "../blocks/Rows";
import { useProjectList } from "../live/projects";
import { isOnPoints, useWaiting } from "../live/waiting";
import type { Waiting } from "../live/waiting";
import { MayDoAll, useMayAt } from "./access";
import {
  NEW_CHAT,
  NEW_PROJECT,
  OVERVIEW,
  WAITING,
  projectAddress,
} from "./address";
import { RecentChats } from "./Chats";
import { EnterProject } from "./EnterProject";
import { LastAct } from "./LastAct";
import { usePersons } from "./persons";
import { sayStanding } from "./standing";
import { Time } from "./Time";
import { WaitingEntry, nameOf } from "./WaitingEntry";

/** How much of a list the overview shows. The page of the list shows all. */
const FIRST = 3;

type State = "all" | ProjectInList["standing"];

/**
 * The first page: what waits for a person, every project with how it stands, and
 * the newest chats.
 */
export function Overview({ entering: fromStart }: { entering: boolean }) {
  const [entering, setEntering] = useState(fromStart);
  const { waiting, complete, unknown } = useWaiting();
  return (
    <MayDoAll>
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
          <ButtonLink main href={NEW_CHAT}>
            New chat
          </ButtonLink>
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
            <Loading unknown={unknown}>
              {!complete && waiting.length === 0 && "The list is loading."}
            </Loading>
            {waiting.length === 0 && complete && !unknown && <None>Nothing waits for you.</None>}
            {waiting.slice(0, FIRST).map((one) => (
              <WaitingEntry key={nameOf(one)} one={one} short />
            ))}
          </Section>
          <Projects waiting={waiting} />
          <RecentChats />
        </Sheet>
      </Page>
    </MayDoAll>
  );
}

/** Every project as a tile. The server filters and counts, and the page shows them in parts. */
function Projects({ waiting }: { waiting: Waiting[] }) {
  const [words, setWords] = useState("");
  const [state, setState] = useState<State>("all");
  const text = words.trim();
  const { data: list, unknown } = useProjectList(state === "all" ? null : state, text);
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
      <Loading unknown={unknown}>{list === null && "The projects are loading."}</Loading>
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
              foot={
                <>
                  <OwnerLine project={project} />
                  {footOf(project, waiting)}
                </>
              }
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

/** Whose project it is, or whether the own one is shared. */
function OwnerLine({ project }: { project: ProjectInList }) {
  const { inside } = usePersons();
  const own = useMayAt()(project, "own");
  const mine = project.shared ? "Shared" : "Private";
  return (
    <>
      {own ? mine : `Belongs to ${inside(project.owner)}`}
      <br />
    </>
  );
}

/** The last lines of a tile: what goes on in the project, or when it last worked. */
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
      {project.archive_full && (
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
    project.lines_waiting +
    project.results_waiting +
    project.pauses_waiting +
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
