import { useState } from "react";

import {
  Bar,
  BarAll,
  BarEntry,
  BarHead,
  BarListed,
  BarNav,
  BarSearch,
  BarSection,
  BarState,
} from "../blocks/Bar";
import { IconButton } from "../blocks/Button";
import { useTabTitle } from "../blocks/tabTitle";
import { Spoken } from "../blocks/Unseen";
import { ICON, NAME } from "../brand";
import { useChanges } from "../live/changes";
import { useNewestChats } from "../live/chats";
import { useProjects, useThreadCounts } from "../live/projects";
import { useRunsAtWork } from "../live/runs";
import { countInMemory, useWaiting } from "../live/waiting";
import { AccountMenu } from "./AccountMenu";
import {
  CHATS,
  NEW_CHAT,
  OF_CONTEXT,
  OVERVIEW,
  RUNS,
  WAITING,
  WORKING,
  chatAddress,
  contextAddress,
  projectAddress,
  resultsAddress,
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
  const inProject = (...names: Page["name"][]) =>
    names.includes(page.name) && open === chosen?.id;
  return (
    <Bar narrow={narrow}>
      {/* The count at the entry changes in silence. */}
      <Spoken>
        {waiting.length === 0 ? "" : sayStanding({ waiting: waiting.length, working: 0 })}
      </Spoken>
      <BarHead
        icon={ICON}
        name={NAME}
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
              <ContextEntry
                projectId={chosen.id}
                current={inProject(...OF_CONTEXT)}
                waiting={countInMemory(waiting, chosen.id)}
              />
              <BarEntry
                icon="results"
                href={resultsAddress(chosen.id)}
                label="Results"
                title="Results of the project"
                current={inProject("results")}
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
        <ChatsInBar page={page} />
      </BarNav>
      <BarState look={connected ? "ok" : "bad"}>
        {connected ? "Connected to the server" : "Not connected to the server"}
      </BarState>
      <AccountMenu onSettings={page.name === "all-settings"} />
    </Bar>
  );
}

/**
 * The chats with the newest texts, and the ways to a new one and to all of them. A server
 * that knows no chats leaves the group out.
 */
function ChatsInBar({ page }: { page: Page }) {
  const chats = useNewestChats();
  if (chats === null) return null;
  return (
    <BarSection
      title="Chats"
      tools={
        <IconButton
          icon="plus"
          label="New chat"
          onClick={() => {
            window.location.hash = NEW_CHAT;
          }}
        />
      }
    >
      {chats.map((chat) => (
        <BarListed
          key={chat.id}
          href={chatAddress(chat.id)}
          label={chat.title}
          current={page.name === "chat" && page.id === chat.id}
        />
      ))}
      <BarAll
        icon="chat"
        href={CHATS}
        label="All chats"
        current={page.name === "chats"}
      />
    </BarSection>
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

interface ContextProps {
  projectId: string;
  current: boolean;
  /** How much waits for a person in the memory of the project. */
  waiting: number;
}

/** The entry for what the agents of the project are given. It says when something waits. */
function ContextEntry({ projectId, current, waiting }: ContextProps) {
  const said = waiting === 0 ? "" : `, ${sayStanding({ waiting, working: 0 })}`;
  return (
    <BarEntry
      icon="context"
      href={contextAddress(projectId, waiting)}
      label="Context"
      title={`Context of the project${said}`}
      current={current}
      count={waiting}
      look="wait"
    />
  );
}
