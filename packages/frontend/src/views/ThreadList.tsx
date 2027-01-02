import { useState } from "react";

import type { Project, ThreadInPage, ThreadPage } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { Picks, SearchField } from "../blocks/Filters";
import type { Choice } from "../blocks/Filters";
import { Form, Input } from "../blocks/Form";
import { Loading } from "../blocks/Loading";
import { LongList, useSoFar } from "../blocks/LongList";
import { None, Page, Section, Sheet, Tools } from "../blocks/Page";
import { Row, Rows } from "../blocks/Rows";
import { openThread, useProject, useThreadPage } from "../live/projects";
import type { ThreadFilter } from "../live/projects";
import { AccessTo, May } from "./access";
import { threadAddress } from "./address";
import { fromHere } from "./fromHere";
import { usePersons } from "./persons";
import type { Persons } from "./persons";
import { ProjectHead } from "./ProjectHead";
import { wordsOf } from "./result";
import { useSending } from "./sending";
import { StandingChip, isPaused } from "./ThreadChip";
import { Time } from "./Time";
import { Unknown } from "./Unknown";

type By = "anyone" | "person" | "coordinator";

interface ListProps {
  projectId: string;
  /** Begin with the threads whose results were not brought in. */
  outside: boolean;
}

/** The threads of a project, with filters, and the way to open one. */
export function ThreadList({ projectId, outside }: ListProps) {
  const { data: project, unknown } = useProject(projectId);
  const [opening, setOpening] = useState(false);
  if (unknown) return <Unknown what="project" />;
  if (project === null) return null;
  return (
    <AccessTo at={project}>
      <Page>
        <ProjectHead project={project} open="threads">
          {project.archived_at == null && (
            <May act="operate">
              <Button
                look="main"
                aria-expanded={opening}
                onClick={() => {
                  setOpening(!opening);
                }}
              >
                New thread
              </Button>
            </May>
          )}
        </ProjectHead>
        <Threads
          project={project}
          // The open threads are what a person looks for first.
          begin={outside ? "outside" : "open"}
          opening={opening}
          cancel={() => {
            setOpening(false);
          }}
        />
      </Page>
    </AccessTo>
  );
}

interface ThreadsProps {
  project: Project;
  /** The state that is picked at first. */
  begin: State;
  /** The form for a new thread is open. */
  opening: boolean;
  cancel: () => void;
}

type State = "all" | NonNullable<ThreadFilter["state"]>;

/** The server filters the threads and counts what each filter would show. */
function Threads({ project, begin, opening, cancel }: ThreadsProps) {
  const persons = usePersons();
  const [words, setWords] = useState("");
  const [state, setState] = useState<State>(begin);
  const [by, setBy] = useState<By>("anyone");
  const filter: ThreadFilter = {
    state: state === "all" ? null : state,
    openedBy: by === "anyone" ? null : by,
    title: words.trim(),
  };
  const soFar = useSoFar({ filter: JSON.stringify(filter) });
  const { data: page, unknown } = useThreadPage(project.id, filter, soFar.most);
  return (
    <>
      {page !== null && (
        <Tools>
          <SearchField label="Find a thread" words={words} change={setWords} />
          <Picks
            label="State"
            choices={statesOf(page.by_state, state)}
            picked={state}
            pick={setState}
          />
          <Picks
            label="Opened by"
            named
            choices={[
              { value: "anyone", label: "Anyone", count: page.by_opener.every },
              { value: "person", label: "A person", count: page.by_opener.person },
              {
                value: "coordinator",
                label: "The coordinator",
                count: page.by_opener.coordinator,
              },
            ]}
            picked={by}
            pick={setBy}
          />
        </Tools>
      )}
      <Sheet>
        {opening && <OpenThread projectId={project.id} cancel={cancel} />}
        <Section title="Threads" bare>
          <Loading unknown={unknown}>{page === null && "The threads are loading."}</Loading>
          {page?.threads.length === 0 && <None>{wordsWithout(page, filter)}</None>}
          {page !== null && page.threads.length > 0 && (
            <LongList
              soFar={soFar}
              shown={page.threads.length}
              of={page.by_state[filter.state ?? "every"]}
            >
              <Rows label="Threads">
                {page.threads.map((thread) => (
                  <Row
                    key={thread.id}
                    href={threadAddress(thread.id)}
                    title={thread.title}
                    about={aboutOf(thread, project, persons)}
                    state={<StandingChip
                        thread={thread}
                        standing={thread.standing}
                        paused={isPaused(thread)}
                      />}
                    when={<Time value={thread.last_run?.opened_at ?? thread.opened_at} />}
                  />
                ))}
              </Rows>
            </LongList>
          )}
        </Section>
      </Sheet>
    </>
  );
}

/** The picks for the state, with how many threads each one would show. */
function statesOf(counts: ThreadPage["by_state"], picked: State): Choice<State>[] {
  const states: Choice<State>[] = [
    { value: "all", label: "All", count: counts.every },
    { value: "open", label: "Open", count: counts.open },
    { value: "working", label: "Working", count: counts.working },
    { value: "waiting", label: "Waiting for you", count: counts.waiting },
    { value: "closed", label: "Closed", count: counts.closed },
  ];
  // Not every project has such threads. Without one the pick is left out.
  if (counts.outside > 0 || picked === "outside") {
    states.push({ value: "outside", label: "Not brought in", count: counts.outside });
  }
  return states;
}

/** What the page says in place of the rows. */
function wordsWithout(page: ThreadPage, filter: ThreadFilter): string {
  // Each group of counts leaves its own pick out. Without a search and without
  // an opener, all of them together are every thread of the project.
  const narrowed = filter.title !== "" || filter.openedBy !== null;
  if (!narrowed && page.by_state.every === 0) {
    return "There is no thread yet. A thread holds runs that build on each other.";
  }
  return "No thread fits.";
}

const WHO: Record<Exclude<ThreadInPage["opened_by"], "person">, string> = {
  coordinator: "the coordinator",
  server: "the server",
};

function aboutOf(thread: ThreadInPage, project: Project, { inside }: Persons): string {
  const by =
    thread.opened_by === "person" ? inside(thread.opened_by_user) : WHO[thread.opened_by];
  const who = `Opened by ${by}.${resultOf(thread, project)}`;
  if (thread.runs === 0) return `No run yet. ${who}`;
  const count = thread.runs === 1 ? "1 run" : `${String(thread.runs)} runs`;
  const inLine = thread.in_line === 0 ? "" : `, ${String(thread.in_line)} in line`;
  return `${count}${inLine}. ${who}`;
}

/** What became of the result of a thread, where there is something to say. */
function resultOf(thread: ThreadInPage, project: Project): string {
  const words = wordsOf({ ...thread, left: thread.work_branch !== null }, project);
  return words === null ? "" : ` Result: ${words.short}.`;
}

/** The form to open a thread. The page of the thread opens. */
function OpenThread({ projectId, cancel }: { projectId: string; cancel: () => void }) {
  const [title, setTitle] = useState("");
  const { sending, failed, send } = useSending();

  function open() {
    const go = fromHere();
    void send(async () => {
      const thread = await openThread(projectId, title);
      go(threadAddress(thread.id));
    });
  }

  return (
    <div className="alone">
      <Card title="New thread">
        <Form label="New thread" send={open}>
          <Input
            label="Title of the thread"
            value={title}
            change={setTitle}
            maxLength={200}
          />
          <Buttons>
            <Button look="main" type="submit" disabled={sending || title.trim() === ""}>
              Open the thread
            </Button>
            <Button onClick={cancel}>Cancel</Button>
          </Buttons>
          {failed !== null && <p role="alert">{failed}</p>}
        </Form>
      </Card>
    </div>
  );
}
