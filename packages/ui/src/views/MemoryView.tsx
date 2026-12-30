import { useState } from "react";

import type { PointPage, Project } from "../api/types";
import { Button } from "../blocks/Button";
import { PickFrom, Picks, SearchField } from "../blocks/Filters";
import { None, Page, Section, Sheet, Tools } from "../blocks/Page";
import { More } from "../blocks/Rows";
import { Unfolds } from "../blocks/Unfold";
import { usePointPage } from "../live/memory";
import type { PointFilter } from "../live/memory";
import { useProject } from "../live/projects";
import { usePointsWaiting } from "../live/waiting";
import { AboutMemory } from "./AboutMemory";
import { IN_MEMORY, KINDS } from "./kinds";
import { LastAct } from "./LastAct";
import "./memory.css";
import { MemoryEntry } from "./MemoryEntry";
import { OnPoints } from "./OnPoints";
import { ProjectHead } from "./ProjectHead";
import "./turn.css";
import { Unknown } from "./Unknown";
import { nameOf } from "./WaitingEntry";

type State = PointFilter["state"];
type Kind = NonNullable<PointFilter["kind"]>;

interface Words {
  label: string;
  /** What a list of them is. */
  means: string;
  /** What stands there without one. */
  none: string;
}

const STATES: Record<State, Words> = {
  in_use: {
    label: "In use",
    means: "The agents of every thread can look these up. They find them by their words.",
    none: "No entry is in use.",
  },
  offered: {
    label: "Offered",
    means:
      "The agents of a thread marked these. Nobody has decided on them yet. The coordinator does so in its next run, unless it asks you.",
    none: "Nothing is offered. Every point was decided on.",
  },
  left_out: {
    label: "Left out",
    means:
      "These did not seem to help later work. Their own thread keeps them. The agents of other threads do not read them.",
    none: "Nothing was left out.",
  },
  out_of_date: {
    label: "Out of date",
    means: "These do not hold any more. No agent reads them.",
    none: "Nothing is out of date.",
  },
  blocked: {
    label: "Blocked",
    means:
      "A person took these away from the agents. No agent reads them. A new point that says the same, word for word, comes here by itself.",
    none: "Nothing is blocked.",
  },
};
const ALL_STATES = Object.keys(STATES) as State[];

/** What stands under "Offered" when the coordinator does not decide. */
const FOR_PERSON =
  "The agents of a thread marked these. In this project a person decides on each of them.";

/** The memory of a project: what its agents learned, and what became of each point. */
export function MemoryView({ projectId }: { projectId: string }) {
  const { data: project, unknown } = useProject(projectId);
  if (unknown) return <Unknown what="project" />;
  if (project === null) return null;
  return (
    <Page>
      <ProjectHead project={project} open="memory" />
      <Entries project={project} />
    </Page>
  );
}

const AT_FIRST: PointFilter = { state: "in_use", kind: null, text: "" };

/** The server filters the entries and counts what each filter would show. */
function Entries({ project }: { project: Project }) {
  const [filter, setFilter] = useState(AT_FIRST);
  const { data: first, unknown } = usePointPage(project.id, filter);
  const questions = usePointsWaiting(project.id);
  const { state, kind, text } = filter;

  if (first === null) {
    return (
      <Sheet slim>
        <Section title="Entries" bare>
          <None>
            {unknown
              ? "The server is older than this page. It does not know the memory of a project yet."
              : "The entries are loading."}
          </None>
        </Section>
      </Sheet>
    );
  }
  // The filters come with the first entry. Whoever used one of them has seen some.
  const isEmpty = filter === AT_FIRST && ALL_STATES.every((one) => first.by_state[one] === 0);
  const isNarrowed = kind !== null || text.trim() !== "";
  const waiting = questions.flatMap((one) => one.points).length;
  // Under a filter a card stands there when the server found one of its points.
  const found = new Set(first.points.map((one) => one.id));
  const cards = questions.filter(
    ({ points }) =>
      state === "offered" && (!isNarrowed || points.some((one) => found.has(one.id))),
  );
  const inCards = new Set(cards.flatMap(({ points }) => points.map((one) => one.id)));
  const hasRows =
    first.points.some((one) => !inCards.has(one.id)) ||
    (first.older && first.by_state[state] > inCards.size);
  return (
    <>
      {!isEmpty && (
        <Tools slim>
          <SearchField
            label="Find in the memory"
            words={text}
            change={(words) => {
              setFilter({ ...filter, text: words });
            }}
          />
          <Picks
            label="State"
            choices={ALL_STATES.map((value) => ({
              value,
              label: STATES[value].label,
              count: first.by_state[value],
            }))}
            picked={state}
            pick={(value) => {
              setFilter({ ...filter, state: value });
            }}
          />
          <PickFrom<Kind | "all">
            label="Kind"
            choices={[
              { value: "all", label: "All kinds" },
              ...IN_MEMORY.map((value) => ({
                value,
                label: KINDS[value].name,
                count: first.by_kind[value],
              })),
            ]}
            picked={kind ?? "all"}
            pick={(value) => {
              setFilter({ ...filter, kind: value === "all" ? null : value });
            }}
          />
        </Tools>
      )}
      <Sheet slim>
        <LastAct />
        {(state === "in_use" || (waiting > 0 && state !== "offered")) && (
          <Section title="About the memory" bare>
            {waiting > 0 && (
              <div className="note room">
                <p>{sayWaiting(waiting)}</p>
                <Button
                  small
                  onClick={() => {
                    setFilter({ ...AT_FIRST, state: "offered" });
                  }}
                >
                  Decide
                </Button>
              </div>
            )}
            {state === "in_use" && <AboutMemory project={project} empty={isEmpty} />}
          </Section>
        )}
        {!isEmpty && (
          <Section title={STATES[state].label} bare>
            <p className="hint onpage">
              {state === "offered" && project.memory === "manual"
                ? FOR_PERSON
                : STATES[state].means}
            </p>
            {cards.length === 0 && !hasRows && (
              <None>{isNarrowed ? "No entry fits." : STATES[state].none}</None>
            )}
            {cards.map((one) => (
              <OnPoints key={nameOf(one)} question={one} inProject />
            ))}
            {hasRows && (
              <Unfolds label="Entries">
                {/* Another filter begins with its first page again. */}
                <PageOf
                  key={JSON.stringify(filter)}
                  page={first}
                  projectId={project.id}
                  filter={filter}
                  inCards={inCards}
                />
              </Unfolds>
            )}
          </Section>
        )}
      </Sheet>
    </>
  );
}

function sayWaiting(count: number): string {
  if (count === 1) return "One point waits for your decision.";
  return `${String(count)} points wait for your decision.`;
}

interface PageProps {
  page: PointPage;
  projectId: string;
  filter: PointFilter;
  /** The points that stand in a card above. They are not listed once more. */
  inCards: ReadonlySet<number>;
}

/** The entries of one page, and below them the way to the page of older ones. */
function PageOf({ page, projectId, filter, inCards }: PageProps) {
  const [further, setFurther] = useState(false);
  const last = page.points.at(-1);
  const isLast = !page.older || last === undefined;
  return (
    <>
      {page.points
        .filter((point) => !inCards.has(point.id))
        .map((point) => (
          <MemoryEntry key={point.id} entry={point} />
        ))}
      {!isLast && !further && (
        <More
          show={() => {
            setFurther(true);
          }}
        >
          Show older ones
        </More>
      )}
      {!isLast && further && (
        <Older after={last.id} projectId={projectId} filter={filter} inCards={inCards} />
      )}
    </>
  );
}

/** The page behind a point. It loads when a person asks for it. */
function Older({ after, ...rest }: Omit<PageProps, "page"> & { after: number }) {
  const { data: page } = usePointPage(rest.projectId, rest.filter, after);
  if (page === null) return null;
  return <PageOf page={page} {...rest} />;
}
