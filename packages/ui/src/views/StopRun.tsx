import { post } from "../api/post";
import { Button } from "../blocks/Button";
import { useSending } from "./sending";

/** The button to stop a run. It goes away when the run is at its end. */
export function StopRun({ runId }: { runId: string }) {
  const { sending, failed, send } = useSending();

  async function stop() {
    await post(`/api/runs/${encodeURIComponent(runId)}/stop`);
  }

  return (
    <>
      <Button look="risk" disabled={sending} onClick={() => void send(stop)}>
        Stop the run
      </Button>
      {failed !== null && <p role="alert">The run could not be stopped. {failed}</p>}
    </>
  );
}
