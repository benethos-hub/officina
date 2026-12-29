// The list of runs, loaded once and then kept current.

import { useEffect, useState } from "react";

import type { Run } from "./api/types";
import { connect } from "./live";

/** Put a changed run into the list. A new run goes on top. */
export function mergeRun(runs: Run[], changed: Run): Run[] {
  if (runs.some((run) => run.id === changed.id)) {
    return runs.map((run) => (run.id === changed.id ? changed : run));
  }
  return [changed, ...runs];
}

async function loadRuns(signal: AbortSignal): Promise<Run[]> {
  const answer = await fetch("/api/runs", { signal });
  if (!answer.ok) throw new Error("The runs could not be loaded.");
  return (await answer.json()) as Run[];
}

/** Ask the server to start a run for a task. */
export async function startRun(task: string): Promise<Run> {
  const answer = await fetch("/api/runs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ task }),
  });
  if (!answer.ok) throw new Error("The run could not be started.");
  return (await answer.json()) as Run;
}

export interface Runs {
  /** The runs, the newest first, or null before the first load. */
  runs: Run[] | null;
  connected: boolean;
}

export function useRuns(): Runs {
  const [runs, setRuns] = useState<Run[] | null>(null);
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    // What changes while the list is loading. It is newer than the list or
    // followed by something newer, so it goes on top of the list.
    let changedMeanwhile: Run[] | null = [];

    return connect(() => "/api/live/runs", {
      async opened(signal) {
        changedMeanwhile = [];
        const loaded = await loadRuns(signal);
        setRuns(changedMeanwhile.reduce(mergeRun, loaded));
        changedMeanwhile = null;
        setConnected(true);
      },
      message(data) {
        const changed = data as Run;
        if (changedMeanwhile !== null) changedMeanwhile.push(changed);
        else setRuns((known) => mergeRun(known ?? [], changed));
      },
      lost() {
        setConnected(false);
      },
    });
  }, []);

  return { runs, connected };
}
