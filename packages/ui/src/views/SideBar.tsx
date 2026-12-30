import { useState } from "react";

import {
  Bar,
  BarEntry,
  BarHead,
  BarNav,
  BarSearch,
  BarSection,
  BarState,
} from "../blocks/Bar";
import { useTabTitle } from "../blocks/tabTitle";
import { Spoken } from "../blocks/Unseen";
import { ICON } from "../brand";
import { useChanges } from "../live/changes";
import { useProjects, useThreadCounts } from "../live/projects";
import { useRunsAtWork } from "../live/runs";
import { useWaiting } from "../live/waiting";
import { AccountMenu } from "./AccountMenu";
import {
  OVERVIEW,
  RUNS,
  WAITING,
  WORKING,
  filesAddress,
  memoryAddress,
  projectAddress,
  settingsAddress,
  threadsAddress,
} from "./address";
import type { Page } from "./address";
import { useBarWidth } from "./barWidth";
import { useChosenProject } from "./chosen";
import { ProjectMenu } from "./ProjectMenu";
import { Search, useSearchKeys } from "./Search";
import { sayStanding } from "./standing";

/**
 * The bar at the side. Its first part leads to the pages over all projects. Its
 * second part belongs to one project.
 */
export function SideBar({ page }: { page: Page }) {
  const { connected } = useChanges();
  const projects = useProjects() ?? [];
  const atWork = useRunsAtWork() ?? [];
  const { waiting } = useWaiting();
  const [narrow, flip] = useBarWidth();
  const [searching, setSearching] = useState(false);
  useSearchKeys(() => {
    setSearching(true);
  });
  const { chosen: chosenId, open, ofConsole } = useChosenProject();
  const chosen = projects.find((one) => one.id === chosenId);
  useTabTitle(
    (within) => waiting.filter((one) => within === null || one.project_id === within).length,
  );

  // A thread and a run are no page of their project. They belong to its threads, and those of
  // the coordinator to its console.
  const isBelow = (page.name === "thread" || page.name === "run") && open === chosen?.id;
  const inProject = (name: Page["name"]) => page.name === name && open === chosen?.id;
  return (
    <Bar narrow={narrow}>
      {/* The count at the entry changes in silence. */}
      <Spoken>
        {waiting.length === 0 ? "" : sayStanding({ waiting: waiting.length, working: 0 })}
      </Spoken>
      <BarHead
        icon={ICON}
        name="agent-xt"
        home={OVERVIEW}
        narrow={narrow}
        flip={flip}
      />
      <BarSearch
        keys="Ctrl K"
        open={() => {
          setSearching(true);
        }}
      />
      {searching && (
        <Search
          close={() => {
            setSearching(false);
          }}
        />
      )}
      <BarNav label="Pages">
        <BarSection title="All projects">
          <BarEntry
            icon="home"
            href={OVERVIEW}
            label="Overview"
            current={page.name === "overview" || page.name === "entering"}
          />
          <BarEntry
            icon="inbox"
            href={WAITING}
            label="Waiting for you"
            title="Waiting for you, in all projects"
            current={page.name === "waiting"}
            count={waiting.length}
            look="wait"
          />
          <BarEntry
            icon="pulse"
            href={WORKING}
            label="Working now"
            title="Working now, in all projects"
            current={page.name === "working"}
            count={atWork.length}
            look="run"
          />
        </BarSection>
        <BarSection title="Project">
          <ProjectMenu projects={projects} chosen={chosen} all={{ waiting, atWork }} />
          {chosen !== undefined && (
            <>
              <BarEntry
                icon="console"
                href={projectAddress(chosen.id)}
                label="Console"
                current={inProject("console") || (isBelow && ofConsole)}
              />
              <ThreadsEntry
                projectId={chosen.id}
                current={inProject("threads") || (isBelow && !ofConsole)}
              />
              <BarEntry
                icon="memory"
                href={memoryAddress(chosen.id)}
                label="Memory"
                title="Memory of the project"
                current={inProject("memory")}
              />
              <BarEntry
                icon="files"
                href={filesAddress(chosen.id)}
                label="Files"
                title="Files of the project"
                current={inProject("files")}
              />
              <BarEntry
                icon="settings"
                href={settingsAddress(chosen.id)}
                label="Settings"
                title="Settings of the project"
                current={inProject("settings")}
              />
            </>
          )}
        </BarSection>
        <BarSection title="Without a project">
          <BarEntry
            icon="run"
            href={RUNS}
            label="Runs"
            title="Runs without a project"
            current={page.name === "runs" || (page.name === "run" && open === null)}
            count={atWork.filter((run) => run.project_id === null).length}
            look="run"
          />
        </BarSection>
      </BarNav>
      <BarState look={connected ? "ok" : "bad"}>
        {connected ? "Connected to the server" : "Not connected to the server"}
      </BarState>
      <AccountMenu />
    </Bar>
  );
}

/** The entry for the threads of the project, with how many are open. */
function ThreadsEntry({ projectId, current }: { projectId: string; current: boolean }) {
  const threads = useThreadCounts(projectId);
  return (
    <BarEntry
      icon="threads"
      href={threadsAddress(projectId)}
      label="Threads"
      current={current}
      count={threads?.open ?? 0}
    />
  );
}
