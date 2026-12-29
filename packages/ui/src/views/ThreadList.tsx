import { useState } from "react";

import type { Project, Run, Thread } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { Picks, SearchField, holds } from "../blocks/Filters";
import { Form, Input } from "../blocks/Form";
import { None, Page, Section, Sheet, Tools } from "../blocks/Page";
import { More, Row, Rows } from "../blocks/Rows";
import { openThread, useProject, useRunsOfProject, useThreads } from "../live/projects";
import { useWaiting } from "../live/waiting";
import { threadAddress } from "./address";
import { ProjectHead } from "./ProjectHead";
import { useSending } from "./sending";
import { ThreadChip } from "./ThreadChip";
import { Time } from "./Time";
import { Unknown } from "./Unknown";

/** How many threads the page shows at first. */
const NEWEST = 20;

type State = "open" | "working" | "waiting" | "closed";
type By = "anyone" | "person" | "coordinator";

/** A thread with what the page knows about it. */
interface Entry {
  thread: Thread;
  /** Its runs, the newest first. */
  runs: Run[];
  /** One of its agents waits for a person. */
  asks: boolean;
}

function isIn(state: State, { thread, runs, asks }: Entry): boolean {
  switch (state) {
    case "open":
      return thread.state === "open";
    case "working":
      return runs.some((run) => run.state === "running" || run.state === "opened");
    case "waiting":
      return asks;
    case "closed":
      return thread.state === "closed";
  }
}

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

/** The filters work on what the page has loaded. */
function Threads({ project, opening, cancel }: ThreadsProps) {
  const threads = useThreads(project.id);
  const runs = useRunsOfProject(project.id) ?? [];
  const waiting = useWaiting() ?? [];
  const [words, setWords] = useState("");
  const [state, setState] = useState<State>("open");
  const [by, setBy] = useState<By>("anyone");
  const [shown, setShown] = useState(NEWEST);
  // The console has a page of its own.
  const all: Entry[] = (threads ?? [])
    .filter((thread) => thread.kind === "work")
    .map((thread) => ({
      thread,
      runs: runs.filter((run) => run.thread_id === thread.id),
      asks: waiting.some((one) => one.thread_id === thread.id),
    }));
  const count = (of: State) => all.filter((one) => isIn(of, one)).length;
  const fitting = all.filter(
    (one) =>
      isIn(state, one) &&
      (by === "anyone" || one.thread.opened_by === by) &&
      holds(one.thread.title, words),
  );
  return (
    <>
      {all.length > 0 && (
        <Tools>
          <SearchField label="Find a thread" words={words} change={setWords} />
          <Picks
            label="State"
            choices={[
              { value: "open", label: "Open", count: count("open") },
              { value: "working", label: "Working", count: count("working") },
              { value: "waiting", label: "Waiting for you", count: count("waiting") },
              { value: "closed", label: "Closed", count: count("closed") },
            ]}
            picked={state}
            pick={setState}
          />
          <Picks
            label="Opened by"
            named
            choices={[
              { value: "anyone", label: "Anyone" },
              { value: "person", label: "A person" },
              { value: "coordinator", label: "The coordinator" },
            ]}
            picked={by}
            pick={setBy}
          />
        </Tools>
      )}
      <Sheet>
        {opening && <OpenThread projectId={project.id} cancel={cancel} />}
        <Section title="Threads" bare>
          {threads === null && <None>The threads are loading.</None>}
          {threads !== null && all.length === 0 && (
            <None>
              There is no thread yet. A thread holds runs that build on each other.
            </None>
          )}
          {all.length > 0 && fitting.length === 0 && <None>No thread fits.</None>}
          {fitting.length > 0 && (
            <Rows label="Threads">
              {fitting.slice(0, shown).map((one) => (
                <Row
                  key={one.thread.id}
                  href={threadAddress(one.thread.id)}
                  title={one.thread.title}
                  about={aboutOf(one)}
                  state={<ThreadChip {...one} />}
                  when={<Time value={lastOf(one)} />}
                />
              ))}
              {fitting.length > shown && (
                <More
                  show={() => {
                    setShown(shown + NEWEST);
                  }}
                >
                  Show older threads
                </More>
              )}
            </Rows>
          )}
        </Section>
      </Sheet>
    </>
  );
}

const WHO: Record<Thread["opened_by"], string> = {
  person: "a person",
  coordinator: "the coordinator",
  server: "the server",
};

function aboutOf({ thread, runs }: Entry): string {
  const who = `Opened by ${WHO[thread.opened_by]}.`;
  if (runs.length === 0) return `No run yet. ${who}`;
  const inLine = runs.filter((run) => run.state === "waiting").length;
  const count = runs.length === 1 ? "1 run" : `${String(runs.length)} runs`;
  return inLine === 0 ? `${count}. ${who}` : `${count}, ${String(inLine)} in line. ${who}`;
}

/** When the newest run of a thread was entered, or when the thread was opened. */
function lastOf({ thread, runs }: Entry): string {
  return runs[0]?.opened_at ?? thread.opened_at;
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
