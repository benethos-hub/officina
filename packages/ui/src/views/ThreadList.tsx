import { useState } from "react";

import type { Project, ThreadInPage, ThreadPage } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { Picks, SearchField } from "../blocks/Filters";
import { Form, Input } from "../blocks/Form";
import { None, Page, Section, Sheet, Tools } from "../blocks/Page";
import { More, Row, Rows } from "../blocks/Rows";
import { openThread, useProject, useThreadPage } from "../live/projects";
import type { ThreadFilter } from "../live/projects";
import { threadAddress } from "./address";
import { ProjectHead } from "./ProjectHead";
import { wordsOf } from "./result";
import { useSending } from "./sending";
import { StandingChip } from "./ThreadChip";
import { Time } from "./Time";
import { Unknown } from "./Unknown";

type By = "anyone" | "person" | "coordinator";

/** The threads of a project, with filters, and the way to open one. */
export function ThreadList({ projectId }: { projectId: string }) {
  const { data: project, unknown } = useProject(projectId);
  const [opening, setOpening] = useState(false);
  if (unknown) return <Unknown what="project" />;
  if (project === null) return null;
  return (
    <Page>
      <ProjectHead project={project} open="threads">
        {project.archived_at == null && (
          <Button
            look="main"
            aria-expanded={opening}
            onClick={() => {
              setOpening(!opening);
            }}
          >
            New thread
          </Button>
        )}
      </ProjectHead>
      <Threads
        project={project}
        opening={opening}
        cancel={() => {
          setOpening(false);
        }}
      />
    </Page>
  );
}

interface ThreadsProps {
  project: Project;
  /** The form for a new thread is open. */
  opening: boolean;
  cancel: () => void;
}

type State = "all" | NonNullable<ThreadFilter["state"]>;

/** The server filters the threads and counts what each filter would show. */
function Threads({ project, opening, cancel }: ThreadsProps) {
  const [words, setWords] = useState("");
  // The open threads are what a person looks for first.
  const [state, setState] = useState<State>("open");
  const [by, setBy] = useState<By>("anyone");
  const filter: ThreadFilter = {
    state: state === "all" ? null : state,
    openedBy: by === "anyone" ? null : by,
    title: words.trim(),
  };
  const first = useThreadPage(project.id, filter);
  return (
    <>
      {first !== null && (
        <Tools>
          <SearchField label="Find a thread" words={words} change={setWords} />
          <Picks
            label="State"
            choices={[
              { value: "all", label: "All", count: first.by_state.every },
              { value: "open", label: "Open", count: first.by_state.open },
              { value: "working", label: "Working", count: first.by_state.working },
              { value: "waiting", label: "Waiting for you", count: first.by_state.waiting },
              { value: "closed", label: "Closed", count: first.by_state.closed },
            ]}
            picked={state}
            pick={setState}
          />
          <Picks
            label="Opened by"
            named
            choices={[
              { value: "anyone", label: "Anyone", count: first.by_opener.every },
              { value: "person", label: "A person", count: first.by_opener.person },
              {
                value: "coordinator",
                label: "The coordinator",
                count: first.by_opener.coordinator,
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
          {first === null && <None>The threads are loading.</None>}
          {first?.threads.length === 0 && <None>{wordsWithout(first, filter)}</None>}
          {first !== null && first.threads.length > 0 && (
            <Rows label="Threads">
              {/* Another filter begins with its first page again. */}
              <PageOf
                key={JSON.stringify(filter)}
                page={first}
                project={project}
                filter={filter}
              />
            </Rows>
          )}
        </Section>
      </Sheet>
    </>
  );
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

interface PageProps {
  page: ThreadPage;
  project: Project;
  filter: ThreadFilter;
}

/** The rows of one page, and below them the way to the page of older threads. */
function PageOf({ page, project, filter }: PageProps) {
  const [further, setFurther] = useState(false);
  const last = page.threads.at(-1);
  return (
    <>
      {page.threads.map((thread) => (
        <Row
          key={thread.id}
          href={threadAddress(thread.id)}
          title={thread.title}
          about={aboutOf(thread, project)}
          state={<StandingChip standing={thread.standing} />}
          when={<Time value={thread.last_run?.opened_at ?? thread.opened_at} />}
        />
      ))}
      {page.older && last !== undefined && !further && (
        <More
          show={() => {
            setFurther(true);
          }}
        >
          Show older threads
        </More>
      )}
      {page.older && last !== undefined && further && (
        <Older key={last.id} after={last.id} project={project} filter={filter} />
      )}
    </>
  );
}

/** The page behind a thread. It loads when a person asks for it. */
function Older({ after, project, filter }: Omit<PageProps, "page"> & { after: string }) {
  const page = useThreadPage(project.id, filter, after);
  if (page === null) return null;
  return <PageOf page={page} project={project} filter={filter} />;
}

const WHO: Record<ThreadInPage["opened_by"], string> = {
  person: "a person",
  coordinator: "the coordinator",
  server: "the server",
};

function aboutOf(thread: ThreadInPage, project: Project): string {
  const who = `Opened by ${WHO[thread.opened_by]}.${resultOf(thread, project)}`;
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
    void send(async () => {
      const thread = await openThread(projectId, title);
      window.location.hash = threadAddress(thread.id);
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
            autoFocus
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
