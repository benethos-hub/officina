import type { ReactNode } from "react";

import type { Project } from "../api/types";
import { Chip } from "../blocks/Chip";
import { PageHead } from "../blocks/PageHead";
import type { Tab } from "../blocks/PageHead";
import { useThreadCounts } from "../live/projects";
import { useRunsAtWork } from "../live/runs";
import { useWaiting } from "../live/waiting";
import {
  OVERVIEW,
  filesAddress,
  memoryAddress,
  projectAddress,
  settingsAddress,
  threadsAddress,
} from "./address";
import { standingOf } from "./standing";
import type { Standing } from "./standing";

const PAGES = ["console", "threads", "memory", "files", "settings"] as const;
type Open = (typeof PAGES)[number];

const NAMES: Record<Open, string> = {
  console: "Console",
  threads: "Threads",
  memory: "Memory",
  files: "Files",
  settings: "Settings",
};

interface Props {
  project: Project;
  /** The page of the project that is open. */
  open: Open;
  /** The buttons of the page. */
  children?: ReactNode;
}

/** The head of the pages of a project: its name, how it stands and its tabs. */
export function ProjectHead({ project, open, children }: Props) {
  const { waiting } = useWaiting();
  const atWork = useRunsAtWork() ?? [];
  const threads = useThreadCounts(project.id);
  const addresses: Record<Open, string> = {
    console: projectAddress(project.id),
    threads: threadsAddress(project.id),
    memory: memoryAddress(project.id),
    files: filesAddress(project.id),
    settings: settingsAddress(project.id),
  };
  const tabs: Tab[] = PAGES.map((one) => ({
    label: NAMES[one],
    address: addresses[one],
    icon: one,
    // The open threads are counted, on every tab.
    count: one === "threads" && threads !== null && threads.open > 0 ? threads.open : undefined,
  }));
  return (
    <PageHead
      steps={[{ label: "Overview", address: OVERVIEW }, { label: project.name }]}
      title={project.name}
      tabs={tabs}
      open={addresses[open]}
      tabName={`${NAMES[open]} of ${project.name}`}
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
