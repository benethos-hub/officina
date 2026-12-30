import type { ReactNode } from "react";

import type { Project } from "../api/types";
import { Chip } from "../blocks/Chip";
import { PageHead } from "../blocks/PageHead";
import { Tabs } from "../blocks/Tabs";
import type { Tab } from "../blocks/Tabs";
import { useCountOfAttachments } from "../live/files";
import { useCountInUse } from "../live/memory";
import { useThreadCounts } from "../live/projects";
import { useRunsAtWork } from "../live/runs";
import { useCountOfSkills } from "../live/skills";
import { countInMemory, useWaiting } from "../live/waiting";
import {
  OF_CONTEXT,
  OVERVIEW,
  attachmentsAddress,
  contextAddress,
  instructionsAddress,
  memoryAddress,
  projectAddress,
  resultsAddress,
  settingsAddress,
  skillsAddress,
  threadsAddress,
} from "./address";
import { sayStanding, standingOf } from "./standing";
import type { Standing } from "./standing";

const PAGES = ["console", "threads", "context", "results", "settings"] as const;
type PageOfContext = (typeof OF_CONTEXT)[number];
type Open = Exclude<(typeof PAGES)[number], "context"> | PageOfContext;

const NAMES = {
  console: "Console",
  threads: "Threads",
  context: "Context",
  results: "Results",
  settings: "Settings",
  memory: "Memory",
  attachments: "Attachments",
  instructions: "Instructions",
  skills: "Skills",
} satisfies Record<Open | "context", string>;

const ADDRESSES = {
  console: projectAddress,
  threads: threadsAddress,
  results: resultsAddress,
  settings: settingsAddress,
  memory: memoryAddress,
  attachments: attachmentsAddress,
  instructions: instructionsAddress,
  skills: skillsAddress,
} satisfies Record<Open, (projectId: string) => string>;

function isOfContext(open: Open): open is PageOfContext {
  return OF_CONTEXT.some((one) => one === open);
}

interface Props {
  project: Project;
  /** The page of the project that is open. */
  open: Open;
  /** The page of the row below, where the open one has some: its name and that row. */
  part?: { name: string; tabs: ReactNode };
  /** The buttons of the page. */
  children?: ReactNode;
}

/** The head of the pages of a project: its name, how it stands and its tabs. */
export function ProjectHead({ project, open, part, children }: Props) {
  const { waiting } = useWaiting();
  const atWork = useRunsAtWork() ?? [];
  const threads = useThreadCounts(project.id);
  const inMemory = countInMemory(waiting, project.id);
  const mark = markFor(inMemory);
  // Context is no page of its own.
  const addressOf = (one: (typeof PAGES)[number]) =>
    one === "context" ? contextAddress(project.id, inMemory) : ADDRESSES[one](project.id);
  const tabs: Tab[] = PAGES.map((one) => ({
    label: NAMES[one],
    address: addressOf(one),
    icon: one,
    // The open threads are counted, on every tab.
    ...(one === "threads" && { count: threads?.open }),
    // What waits stands one row below. The mark leads there.
    ...(one === "context" && mark),
  }));
  return (
    <PageHead
      steps={[{ label: "Overview", address: OVERVIEW }, { label: project.name }]}
      title={project.name}
      tabs={tabs}
      open={addressOf(isOfContext(open) ? "context" : open)}
      under={
        isOfContext(open) && (
          <>
            <ContextTabs project={project} open={open} mark={mark} />
            {part?.tabs}
          </>
        )
      }
      tabName={`${part?.name ?? NAMES[open]} of ${project.name}`}
      within={project.id}
    >
      <ProjectChip
        project={project}
        standing={standingOf(project, { waiting, atWork })}
      />
      {children}
    </PageHead>
  );
}

type Mark = Pick<Tab, "waiting" | "title">;

/** What a tab shows when something waits behind it for a person. */
function markFor(waiting: number): Mark {
  return waiting === 0 ? {} : { waiting, title: sayStanding({ waiting, working: 0 }) };
}

interface ContextTabsProps {
  project: Project;
  open: PageOfContext;
  /** What waits in the memory. */
  mark: Mark;
}

/** The pages with what the agents are given, each with how much of it there is. */
function ContextTabs({ project, open, mark }: ContextTabsProps) {
  const { id, name, skills } = project;
  const counts: Partial<Record<PageOfContext, number | null>> = {
    memory: useCountInUse(id),
    attachments: useCountOfAttachments(project),
    skills: useCountOfSkills(skills),
  };
  return (
    <Tabs
      label={`${NAMES.context} of ${name}`}
      tabs={OF_CONTEXT.map((one) => ({
        label: NAMES[one],
        address: ADDRESSES[one](id),
        icon: one,
        count: counts[one] ?? undefined,
        ...(one === "memory" && mark),
      }))}
      open={ADDRESSES[open](id)}
    />
  );
}

interface ChipProps {
  project: Project;
  standing: Standing;
}

/** How a project stands. What needs a person comes first. */
export function ProjectChip({ project, standing }: ChipProps) {
  if (project.archived_at != null) return <Chip look="idle">archived</Chip>;
  if (standing.waiting > 0) return <Chip look="wait">needs you</Chip>;
  if (standing.working > 0) return <Chip look="run">working</Chip>;
  return <Chip look="idle">at rest</Chip>;
}
