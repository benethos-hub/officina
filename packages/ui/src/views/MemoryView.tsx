import { useState } from "react";

import type { PointPage } from "../api/types";
import { PickFrom, Picks, SearchField } from "../blocks/Filters";
import { None, Page, Section, Sheet, Tools } from "../blocks/Page";
import { More } from "../blocks/Rows";
import { Unfolds } from "../blocks/Unfold";
import { usePointPage } from "../live/memory";
import type { PointFilter } from "../live/memory";
import { useProject } from "../live/projects";
import { AboutMemory } from "./AboutMemory";
import { KINDS } from "./kinds";
import "./memory.css";
import { MemoryEntry } from "./MemoryEntry";
import { ProjectHead } from "./ProjectHead";
import { Unknown } from "./Unknown";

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
      "The agents of a thread marked these. Nobody has decided on them yet. The coordinator does so in its next run.",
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
const ALL_KINDS: Kind[] = [
  "decision",
  "convention",
  "fact",
  "warning",
  "question",
  "finding",
];

/** The memory of a project: what its agents learned, and what became of each point. */
export function MemoryView({ projectId }: { projectId: string }) {
  const { data: project, unknown } = useProject(projectId);
  if (unknown) return <Unknown what="project" />;
  if (project === null) return null;
  return (
    <Page>
      <ProjectHead project={project} open="memory" />
      <Entries projectId={project.id} />
    </Page>
  );
}

const AT_FIRST: PointFilter = { state: "in_use", kind: null, text: "" };

/** The server filters the entries and counts what each filter would show. */
function Entries({ projectId }: { projectId: string }) {
  const [filter, setFilter] = useState(AT_FIRST);
  const { data: first, unknown } = usePointPage(projectId, filter);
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
              ...ALL_KINDS.map((value) => ({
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
        {state === "in_use" && (
          <Section title="About the memory" bare>
            <AboutMemory projectId={projectId} open={isEmpty} />
          </Section>
        )}
        <Section title={isEmpty ? "Entries" : STATES[state].label} bare>
          {isEmpty ? (
            <None>
              This project has learned nothing yet. When a thread comes to rest, the
              coordinator looks at what its agents marked. It takes in what helps later work.
            </None>
          ) : (
            <p className="hint onpage">{STATES[state].means}</p>
          )}
          {!isEmpty && first.points.length === 0 && (
            <None>{isNarrowed ? "No entry fits." : STATES[state].none}</None>
          )}
          {first.points.length > 0 && (
            <Unfolds label="Entries">
              {/* Another filter begins with its first page again. */}
              <PageOf
                key={JSON.stringify(filter)}
                page={first}
                projectId={projectId}
                filter={filter}
              />
            </Unfolds>
          )}
        </Section>
      </Sheet>
    </>
  );
}

interface PageProps {
  page: PointPage;
  projectId: string;
  filter: PointFilter;
}

/** The entries of one page, and below them the way to the page of older ones. */
function PageOf({ page, projectId, filter }: PageProps) {
  const [further, setFurther] = useState(false);
  const last = page.points.at(-1);
  const isLast = !page.older || last === undefined;
  return (
    <>
      {page.points.map((point) => (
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
      {!isLast && further && <Older after={last.id} projectId={projectId} filter={filter} />}
    </>
  );
}

/** The page behind a point. It loads when a person asks for it. */
function Older({ after, projectId, filter }: Omit<PageProps, "page"> & { after: number }) {
  const { data: page } = usePointPage(projectId, filter, after);
  if (page === null) return null;
  return <PageOf page={page} projectId={projectId} filter={filter} />;
}
