import type { ReactNode } from "react";

import type { Run } from "../api/types";
import { useTabTitle } from "../blocks/tabTitle";
import { ICON } from "../brand";
import { useChanges } from "../live/changes";
import { useProjects } from "../live/projects";
import { useRunsAtWork } from "../live/runs";
import { useWaiting } from "../live/waiting";
import {
  OVERVIEW,
  RUNS,
  WAITING,
  isSamePage,
  projectAddress,
  runAddress,
  threadsAddress,
} from "./address";
import { Chip } from "../blocks/Chip";
import { RunChip } from "./RunChip";
import { Colours } from "./Colours";

/** The bar at the side: the lists, what works now and what waits for a person. */
export function SideBar({ address }: { address: string }) {
  const { connected } = useChanges();
  const projects = useProjects() ?? [];
  const atWork = useRunsAtWork() ?? [];
  const waiting = useWaiting() ?? [];
  const asking = new Set(waiting.map((one) => one.run_id));
  useTabTitle(
    (within) => waiting.filter((one) => within === null || one.project_id === within).length,
  );

  function link(to: string, content: ReactNode, look?: "sub" | "deep") {
    return (
      <a
        key={to}
        href={to}
        className={look}
        aria-current={isSamePage(to, address) ? "page" : undefined}
      >
        {content}
      </a>
    );
  }

  return (
    <aside className="side">
      <div className="brand">
        <img src={ICON} alt="" />
        <span>
          agent-xt<small>command and control</small>
        </span>
      </div>
      <nav className="nav" aria-label="Pages">
        {link(
          WAITING,
          <>
            Waiting for you
            {waiting.length > 0 && <span className="count">{waiting.length}</span>}
          </>,
        )}
        {link(OVERVIEW, "Projects")}
        {projects.map((one) => {
          const [page, ofConsole] = [threadsAddress(one.id), projectAddress(one.id)];
          const isOpen = isSamePage(address, page) || isSamePage(address, ofConsole);
          return [
            link(page, one.name, "sub"),
            isOpen && link(ofConsole, "Console", "deep"),
          ];
        })}
        {link(RUNS, "Runs without a project")}
        {atWork.length > 0 && <h2>Working now</h2>}
        {atWork.map((run) =>
          link(
            runAddress(run.id),
            <>
              {asking.has(run.id) ? (
                <Chip look="wait">asks</Chip>
              ) : (
                <RunChip state={run.state} />
              )}
              <span className="short">{nameOf(run)}</span>
            </>,
          ),
        )}
      </nav>
      <div className="foot">
        <span role="status">
          <Chip look={connected ? "ok" : "bad"}>
            {connected ? "connected" : "not connected"}
          </Chip>
        </span>
        <Colours />
      </div>
    </aside>
  );
}

/** A run of a thread is known by the title of the thread. Every console has the same. */
function nameOf(run: Run): string {
  if (run.thread === null) return run.task;
  return run.project === null ? run.thread : `${run.thread}, ${run.project}`;
}
