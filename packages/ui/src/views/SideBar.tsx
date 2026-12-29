import { Bar, BarEntry, BarHead, BarNav, BarSection, BarState } from "../blocks/Bar";
import { useTabTitle } from "../blocks/tabTitle";
import { ICON } from "../brand";
import { useChanges } from "../live/changes";
import { useProjects } from "../live/projects";
import { useRunsAtWork } from "../live/runs";
import { useWaiting } from "../live/waiting";
import { AccountMenu } from "./AccountMenu";
import {
  OVERVIEW,
  RUNS,
  WAITING,
  WORKING,
  projectAddress,
  settingsAddress,
  threadsAddress,
} from "./address";
import type { Page } from "./address";
import { useChosenProject } from "./chosen";
import { keep, useKept } from "./kept";
import { ProjectMenu } from "./ProjectMenu";

const WIDTH = "agent-xt-bar";

/**
 * The bar at the side. Its first part leads to the pages over all projects. Its
 * second part belongs to one project.
 */
export function SideBar({ page }: { page: Page }) {
  const { connected } = useChanges();
  const projects = useProjects() ?? [];
  const atWork = useRunsAtWork() ?? [];
  const waiting = useWaiting() ?? [];
  const narrow = useKept(WIDTH) === "narrow";
  const { chosen: chosenId, open } = useChosenProject();
  const chosen = projects.find((one) => one.id === chosenId);
  useTabTitle(
    (within) => waiting.filter((one) => within === null || one.project_id === within).length,
  );

  // A thread and a run show no pages of their project. They belong to its threads.
  const isBelow = page.name === "thread" || page.name === "run";
  const inProject = (name: Page["name"]) => page.name === name && open === chosen?.id;
  return (
    <Bar narrow={narrow}>
      <BarHead
        icon={ICON}
        name="agent-xt"
        home={OVERVIEW}
        narrow={narrow}
        flip={() => {
          keep(WIDTH, narrow ? null : "narrow");
        }}
      />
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
                current={inProject("console")}
              />
              <BarEntry
                icon="threads"
                href={threadsAddress(chosen.id)}
                label="Threads"
                current={inProject("threads") || (isBelow && open === chosen.id)}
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
