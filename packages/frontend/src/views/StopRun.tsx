import { post } from "../api/post";
import { Button } from "../blocks/Button";
import { useMay } from "./access";
import { useSending } from "./sending";

interface Props {
  runId: string;
  /** A small button, for a place inside a card. */
  small?: boolean;
}

/** The button to stop a run. It goes away when the run is at its end. */
export function StopRun({ runId, small = false }: Props) {
  const { sending, failed, send } = useSending();
  if (!useMay("operate")) return null;

  async function stop() {
    await post(`/api/runs/${encodeURIComponent(runId)}/stop`);
  }

  return (
    <>
      <Button look="risk" small={small} disabled={sending} onClick={() => void send(stop)}>
        Stop the run
      </Button>
      {failed !== null && <p role="alert">The run could not be stopped. {failed}</p>}
    </>
  );
}
