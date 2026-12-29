import { useState } from "react";

import { post } from "../api/post";

/** The button to stop a run. It goes away when the run is at its end. */
export function StopRun({ runId }: { runId: string }) {
  const [stopping, setStopping] = useState(false);
  const [failed, setFailed] = useState(false);

  async function stop() {
    setStopping(true);
    setFailed(false);
    try {
      await post(`/api/runs/${encodeURIComponent(runId)}/stop`);
    } catch {
      setFailed(true);
      setStopping(false);
    }
  }

  return (
    <div className="form">
      <button type="button" disabled={stopping} onClick={() => void stop()}>
        Stop the run
      </button>
      {failed && <p role="alert">The run could not be stopped.</p>}
    </div>
  );
}
