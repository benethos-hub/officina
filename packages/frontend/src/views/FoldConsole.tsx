import { useState } from "react";

import { Button } from "../blocks/Button";
import { askToFold } from "../live/compaction";
import { KeepForm } from "./KeepForm";
import "./compact.css";
import "./turn.css";

/**
 * The way to have the talk of a console summed up while the coordinator is at rest. No
 * agent is there then, so the server enters a run that does it.
 */
export function FoldConsole({ projectId }: { projectId: string }) {
  const [asking, setAsking] = useState(false);
  return (
    <div className="between">
      <p className="meta">The coordinator is at rest. Its newest runs are not summed up yet.</p>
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
