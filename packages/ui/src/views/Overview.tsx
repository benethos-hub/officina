import { useState } from "react";
import type { ReactNode } from "react";

import type { Project } from "../api/types";
import { Button } from "../blocks/Button";
import { Count } from "../blocks/Chip";
import { Picks, SearchField, holds } from "../blocks/Filters";
import { Link } from "../blocks/Link";
import { None, Page, Section, Sheet } from "../blocks/Page";
import { PageHead } from "../blocks/PageHead";
import { Row, Rows, Tile, Tiles } from "../blocks/Rows";
import { useProjects, useProjectsWithArchive } from "../live/projects";
import { useRunsAlone, useRunsAtWork } from "../live/runs";
import { useWaiting } from "../live/waiting";
import { NEW_PROJECT, OVERVIEW, RUNS, WAITING, projectAddress, runAddress } from "./address";
import { EnterProject } from "./EnterProject";
import { ProjectChip } from "./ProjectHead";
import { RunChip } from "./RunChip";
import { shortOf } from "./short";
import { sayStanding, standingOf } from "./standing";
import type { Standing } from "./standing";
import { Time } from "./Time";
import { WaitingEntry, nameOf } from "./WaitingEntry";

/** How much of a list the overview shows. The page of the list shows all. */
const FIRST = 3;

type State = "all" | "needs" | "working" | "rest" | "archived";

function isIn(state: State, project: Project, standing: Standing): boolean {
  const { waiting, working } = standing;
  // An archived project stands under its own filter alone.
  if (project.archived_at != null || state === "archived") {
    return project.archived_at != null && state === "archived";
  }
  if (state === "needs") return waiting > 0;
  if (state === "working") return working > 0;
  return state === "all" || (waiting === 0 && working === 0);
}

/**
 * The first page: what waits for a person, every project with how it stands, and
 * the newest runs without a project.
 */
export function Overview({ entering: fromStart }: { entering: boolean }) {
  const [entering, setEntering] = useState(fromStart);
  const waiting = useWaiting();
  const asks = waiting ?? [];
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
      </PageHead>
      <Sheet>
        {entering && (
          <div className="alone">
            <EnterProject />
          </div>
        )}
        <Section
          title="Waiting for you"
          mark={asks.length > 0 ? <Count of={asks.length} look="wait" /> : undefined}
          tools={
            asks.length > FIRST && (
              <Link href={WAITING}>Show all {asks.length}</Link>
            )
          }
        >
          {waiting === null && <None>The list is loading.</None>}
          {waiting?.length === 0 && <None>Nothing waits for you.</None>}
          {asks.slice(0, FIRST).map((one) => (
            <WaitingEntry key={nameOf(one)} one={one} />
          ))}
        </Section>
        <Projects asks={asks} />
        <RunsAlone />
      </Sheet>
    </Page>
  );
}

/** Every project as a tile. The filters work on what the page has loaded. */
function Projects({ asks }: { asks: NonNullable<ReturnType<typeof useWaiting>> }) {
  const projects = useProjects();
  const archived = (useProjectsWithArchive() ?? []).filter(
    (project) => project.archived_at != null,
  );
  const atWork = useRunsAtWork() ?? [];
  const [words, setWords] = useState("");
  const [state, setState] = useState<State>("all");
  const all = [...(projects ?? []), ...archived].map((project) => ({
    project,
    standing: standingOf(project, { waiting: asks, atWork }),
  }));
  const count = (of: State) =>
    all.filter((one) => isIn(of, one.project, one.standing)).length;
  const shown = all.filter(
    ({ project, standing }) =>
      isIn(state, project, standing) && holds(project.name, words),
  );
  const none = wordsWithout(projects, shown.length, state);
  return (
    <Section
      title="Projects"
      tools={
        all.length > 0 && (
          <>
            <SearchField label="Find a project" words={words} change={setWords} />
            <Picks
              label="State"
              choices={[
                { value: "all", label: "All", count: count("all") },
                { value: "needs", label: "Needs you", count: count("needs") },
                { value: "working", label: "Working", count: count("working") },
                { value: "rest", label: "At rest", count: count("rest") },
                ...(archived.length > 0
                  ? [{ value: "archived", label: "Archived", count: archived.length } as const]
                  : []),
              ]}
              picked={state}
              pick={setState}
            />
          </>
        )
      }
    >
      {none !== null && <None>{none}</None>}
      <Tiles>
        {shown.map(({ project, standing }) => (
          <Tile
            key={project.id}
            href={projectAddress(project.id)}
            title={project.name}
            state={<ProjectChip project={project} standing={standing} />}
            about={project.description === "" ? undefined : project.description}
            foot={footOf(project, standing)}
            quiet={project.archived_at != null}
          />
        ))}
      </Tiles>
    </Section>
  );
}

/** What the part says in place of its tiles, or null when it shows some. */
function wordsWithout(projects: Project[] | null, shown: number, state: State) {
  if (projects === null) return "The projects are loading.";
  if (shown > 0) return null;
  if (projects.length === 0 && state !== "archived") return "There is no project yet.";
  return "No project fits.";
}

function footOf(project: Project, standing: Standing): ReactNode {
  if (project.archived_at != null) {
    return (
      <>
        In the archive since <Time value={project.archived_at} />
      </>
    );
  }
  if (standing.waiting > 0 || standing.working > 0) return sayStanding(standing);
  return project.repository === null
    ? "Without a repository"
    : `Repository ${project.repository}`;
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
