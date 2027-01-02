import { useState } from "react";

import { Button } from "../blocks/Button";
import { askToFold } from "../live/compaction";
import type { ToFold } from "../live/compaction";
import { useMay } from "./access";
import { KeepForm } from "./KeepForm";
import "./compact.css";
import "./turn.css";

/**
 * The way to have the talk of a console summed up while the coordinator is at rest. No
 * agent is there then, so the server enters a run that does it.
 */
export function FoldConsole({ projectId, runs }: { projectId: string; runs: ToFold }) {
  const [asking, setAsking] = useState(false);
  // The line says what is not summed up and offers to do it.
  if (!useMay("operate")) return null;
  const { from, to } = runs;
  const left =
    from === to ? `Run ${String(from)} is` : `Runs ${String(from)} to ${String(to)} are`;
  return (
    <div className="between">
      <p className="meta">The coordinator is at rest. {left} not summed up yet.</p>
      {asking ? (
        <KeepForm
          label="Compact the talk with the coordinator"
          when="The coordinator does it in a run of its own, at once."
          ask={(keep) => askToFold(projectId, keep)}
          done={() => {
            setAsking(false);
          }}
        />
      ) : (
        <Button
          small
          aria-label="Compact the talk with the coordinator now"
          onClick={() => {
            setAsking(true);
          }}
        >
          Compact now
        </Button>
      )}
    </div>
  );
}
