import { useState } from "react";

import type { PointPage, PointQuestion, Project } from "../api/types";
import { Button } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { PickFrom, Picks, SearchField } from "../blocks/Filters";
import { Link } from "../blocks/Link";
import { Loading } from "../blocks/Loading";
import { useSoFar } from "../blocks/LongList";
import type { SoFar } from "../blocks/LongList";
import { None, Page, Section, Sheet, Tools } from "../blocks/Page";
import { canChangeMemory, isSearch, useArchive, usePointPage } from "../live/memory";
import type { PointFilter } from "../live/memory";
import { useProject } from "../live/projects";
import { useThread } from "../live/threads";
import { usePointsWaiting } from "../live/waiting";
import { AccessTo, May, useMay } from "./access";
import { AboutMemory } from "./AboutMemory";
import { memoryAddress, threadAddress } from "./address";
import { DirectoryOfMemory } from "./DirectoryOfMemory";
import { EntriesInUse } from "./EntriesInUse";
import { EntryForm } from "./EntryForm";
import { EntryList } from "./EntryList";
import { KINDS, kindsToPick } from "./kinds";
import { LastAct } from "./LastAct";
import { LimitsOfMemory } from "./LimitsOfMemory";
import "./memory.css";
import { NotesInMemory } from "./NotesInMemory";
import { OneEntry } from "./OneEntry";
import { OnPoints } from "./OnPoints";
import { ProjectHead } from "./ProjectHead";
import "./turn.css";
import { Unknown } from "./Unknown";
import { nameOf } from "./WaitingEntry";

type State = PointFilter["state"];
type Kind = NonNullable<PointFilter["kind"]>;

interface Words {
  label: string;
  /** What stands there without one. */
  none: string;
}

const STATES: Record<State, Words> = {
  in_use: { label: "In use", none: "No entry is in use." },
  offered: { label: "Offered", none: "Nothing is offered. Every point was decided on." },
  left_out: { label: "Left out", none: "Nothing was left out." },
  out_of_date: { label: "Out of date", none: "Nothing is out of date." },
  blocked: { label: "Blocked", none: "Nothing is blocked." },
};
const ALL_STATES = Object.keys(STATES) as State[];

/** What a list of points is that no agent looks up. */
const MEANS: Record<Exclude<State, "in_use">, string> = {
  offered:
    "The agents of a thread marked these. Nobody has decided on them yet. The coordinator does so in its next run, unless you do it before.",
  left_out:
    "These did not seem to help later work. Their own thread keeps them. The agents of other threads do not read them.",
  out_of_date: "These do not hold any more. No agent reads them.",
  blocked:
    "A person took these away from the agents. No agent reads them. A new point that says the same, word for word, comes here by itself.",
};
/** The same for one who may not decide. */
const OFFERED_TO_READ =
  "The agents of a thread marked these. Nobody has decided on them yet.";
/** What stands under "Offered" when the coordinator does not decide. */
const FOR_PERSON =
  "The agents of a thread marked these. In this project a person decides on each of them.";

/** What stands above the points of one state. */
function meansOf(state: Exclude<State, "in_use">, project: Project, mayDecide: boolean) {
  if (state !== "offered") return MEANS[state];
  if (project.memory === "manual") return FOR_PERSON;
  return mayDecide ? MEANS.offered : OFFERED_TO_READ;
}

interface Props {
  projectId: string;
  /** The number of the one entry that a link leads to. */
  entry?: number | undefined;
  /** The id of a thread. The page shows what came from it alone. */
  from?: string | undefined;
  /** A link led to the notes of the coordinator. */
  notes?: boolean | undefined;
}

/**
 * The memory of a project: what its agents learned, what became of each point, and what a
 * person can do with it. Below that stand the notes of the coordinator.
 */
export function MemoryView({ projectId, entry, from, notes = false }: Props) {
  const { data: project, unknown } = useProject(projectId);
  const [writing, setWriting] = useState(false);
  if (unknown) return <Unknown what="project" />;
  if (project === null) return null;
  if (entry !== undefined) {
    return (
      <AccessTo at={project}>
        <OneEntry project={project} number={entry} />
      </AccessTo>
    );
  }
  return (
    <AccessTo at={project}>
      <Page>
        <ProjectHead project={project} open="memory">
          {/* What a person writes comes from no thread. */}
          {canChangeMemory(project) && from === undefined && (
            <May act="own">
              <Button
                look="main"
                aria-expanded={writing}
                onClick={() => {
                  setWriting(!writing);
                }}
              >
                Write an entry
              </Button>
            </May>
          )}
        </ProjectHead>
        <Entries
          project={project}
          from={from}
          notes={notes}
          writing={writing}
          close={() => {
            setWriting(false);
          }}
        />
      </Page>
    </AccessTo>
  );
}

interface EntriesProps extends Pick<Props, "from" | "notes"> {
  project: Project;
  /** The form for a new entry is open. */
  writing: boolean;
  close: () => void;
}

/** The server filters the entries and counts what each filter would show. */
function Entries({ project, from, notes = false, writing, close }: EntriesProps) {
  const [atFirst] = useState<PointFilter>({
    state: "in_use",
    kind: null,
    text: "",
    thread: from,
  });
  const mayChange = useMay("own");
  const [filter, setFilter] = useState(atFirst);
  const { state, kind, text } = filter;
  const waiting = usePointsWaiting(project.id).filter(
    (one) => from === undefined || one.thread_id === from,
  );
  const key = JSON.stringify(filter);
  const soFar = useSoFar({ filter: key });
  // What waits for a person stands in cards. It takes no room from the rows.
  const inCards = state === "offered" ? waiting.flatMap((one) => one.points).length : 0;
  const { data: first, unknown } = usePointPage(project.id, filter, soFar.most + inCards);
  // The pinned entries stand by themselves, so the others are asked for without them.
  const hasPins = state === "in_use" && first !== null && first.pinned_characters > 0;
  const pinsSoFar = useSoFar({ filter: key });
  const { data: pins, unknown: noPins } = usePointPage(
    project.id,
    hasPins ? { ...filter, pinned: true } : null,
    pinsSoFar.most,
  );
  const { data: unpinned, unknown: noOthers } = usePointPage(
    project.id,
    hasPins ? { ...filter, pinned: false } : null,
    soFar.most,
  );
  const [stand, setStand] = useState(0);
  const archive = useArchive(project.id, stand);
  // Nobody makes room in the archive of an archived project.
  const isFull = canChangeMemory(project) && archive?.full === true;
  /** How often a person came from the line that says so. Each time the question opens. */
  const [clearings, setClearings] = useState(0);

  if (first === null) {
    return (
      <Sheet slim>
        <Section title="Entries" bare>
          {unknown && from !== undefined ? (
            // The server refuses a thread that is none.
            <None>
              This address names no thread, so nothing can be shown from one.{" "}
              <Link href={memoryAddress(project.id)}>Show the whole memory</Link>
            </None>
          ) : (
            <Loading unknown={unknown}>The entries are loading.</Loading>
          )}
        </Section>
      </Sheet>
    );
  }
  // The filters come with the first entry. Whoever used one of them has seen some.
  const isEmpty =
    filter === atFirst &&
    from === undefined &&
    ALL_STATES.every((one) => first.by_state[one] === 0);
  const isNarrowed = kind !== null || isSearch(filter) || from !== undefined;
  const none = isNarrowed ? "No entry fits." : STATES[state].none;
  const asks = mayChange && waiting.length > 0 && state !== "offered";
  const inUse = !hasPins
    ? { others: { page: first, soFar } }
    : pins !== null && unpinned !== null
      ? { pinned: { page: pins, soFar: pinsSoFar }, others: { page: unpinned, soFar } }
      : null;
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
              ...kindsToPick(first.by_kind.question > 0 ? "question" : kind).map((value) => ({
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
        {(isFull || asks || writing || state === "in_use" || from !== undefined) && (
          <Section title="About the memory" bare>
            {from !== undefined && <OfThread projectId={project.id} id={from} />}
            {isFull && (
              <p className="hint onpage">
                The archive of the memory is full. It still takes new points.{" "}
                <May act="own">
                  <Button
                    small
                    onClick={() => {
                      setFilter({ ...atFirst });
                      setClearings(clearings + 1);
                    }}
                  >
                    Make room
                  </Button>
                </May>
              </p>
            )}
            {asks && (
              <div className="note room">
                <p>{sayWaiting(waiting)}</p>
                <Button
                  small
                  onClick={() => {
                    setFilter({ ...atFirst, state: "offered" });
                  }}
                >
                  Decide
                </Button>
              </div>
            )}
            {writing && (
              <Card title="A new entry">
                <EntryForm project={project} pinned={first.pinned_characters} close={close} />
              </Card>
            )}
            {state === "in_use" && from === undefined && (
              <>
                <AboutMemory project={project} empty={isEmpty} />
                {!isEmpty && <DirectoryOfMemory project={project} />}
                <LimitsOfMemory
                  key={clearings}
                  project={project}
                  archive={archive}
                  again={() => {
                    setStand((before) => before + 1);
                  }}
                  clearing={clearings > 0}
                />
              </>
            )}
          </Section>
        )}
        {!isEmpty && state === "in_use" && inUse !== null && (
          <EntriesInUse project={project} filter={filter} none={none} {...inUse} />
        )}
        {inUse === null && (
          <Section title="Entries" bare>
            <Loading unknown={noPins || noOthers}>The entries are loading.</Loading>
          </Section>
        )}
        {/* A note is of no other kind, comes from no thread and is in use. */}
        {state === "in_use" && kind === null && from === undefined && (
          <NotesInMemory
            project={project}
            words={text}
            led={notes && inUse !== null}
          />
        )}
        {state !== "in_use" && (
          <Section title={STATES[state].label} bare>
            <p className="hint onpage">
              {meansOf(state, project, mayChange)}
            </p>
            <Others
              project={project}
              filter={filter}
              page={first}
              soFar={soFar}
              none={none}
              isNarrowed={isNarrowed}
            />
          </Section>
        )}
      </Sheet>
    </>
  );
}

/** Say what waits. The points of a thread can share a question, and marks count that once. */
function sayWaiting(questions: PointQuestion[]): string {
  const points = questions.flatMap((one) => one.points).length;
  if (points === 1) return "One point waits for your decision.";
  const wait = `${String(points)} points wait for your decision`;
  if (points === questions.length) return `${wait}.`;
  return `${wait}, in ${
    questions.length === 1 ? "one question" : `${String(questions.length)} questions`
  }.`;
}

/** Says that the page shows a part of the memory, with the ways to the thread and to all. */
function OfThread({ projectId, id }: { projectId: string; id: string }) {
  const { data: thread } = useThread(id);
  return (
    <p className="hint onpage">
      Only what came from{" "}
      {thread === null ? (
        "one thread"
      ) : (
        <>
          the thread <Link href={threadAddress(id)}>{thread.title}</Link>
        </>
      )}
      . <Link href={memoryAddress(projectId)}>Show the whole memory</Link>
    </p>
  );
}

interface OthersProps {
  project: Project;
  filter: PointFilter;
  page: PointPage;
  soFar: SoFar;
  none: string;
  isNarrowed: boolean;
}

/** The points that no agent looks up. What waits for a person stands first, in cards. */
function Others({ project, filter, page, soFar, none, isNarrowed }: OthersProps) {
  const { points } = page;
  const mayDecide = useMay("own");
  const questions = usePointsWaiting(project.id);
  // Under a filter a card stands there when the server found one of its points.
  const found = new Set(points.map((one) => one.id));
  // Without a card the points stand as rows.
  const cards = questions.filter(
    (one) =>
      mayDecide &&
      filter.state === "offered" &&
      (!isNarrowed || one.points.some(({ id }) => found.has(id))),
  );
  const inCards = new Set(cards.flatMap((one) => one.points.map(({ id }) => id)));
  const entries = points.filter(({ id }) => !inCards.has(id));
  return (
    <>
      {cards.length === 0 && entries.length === 0 && <None>{none}</None>}
      {cards.map((one) => (
        <OnPoints key={nameOf(one)} question={one} inProject />
      ))}
      {entries.length > 0 && (
        <EntryList
          label="Entries"
          project={project}
          filter={filter}
          soFar={soFar}
          page={page}
          entries={entries}
        />
      )}
    </>
  );
}
