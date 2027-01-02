import { useState } from "react";

import type { ResultToConfirm } from "../api/types";
import { Ask } from "../blocks/Ask";
import { HintedButton, HintedButtons } from "../blocks/Button";
import { Link } from "../blocks/Link";
import { closeThread } from "../live/threads";
import { useMay } from "./access";
import { projectAddress, runAddress, threadAddress } from "./address";
import { onDeciding } from "./result";
import { useSending } from "./sending";
import { Time } from "./Time";

interface Props {
  one: ResultToConfirm;
  /** It stands on the page of its thread, so it names no way to it. */
  atThread?: boolean;
}

/**
 * A result that the coordinator checked, in a project where a person confirms each one. The
 * person closes its thread with the result or without it.
 */
export function CheckedResult({ one, atThread = false }: Props) {
  // The entry goes away when the server says that it does not wait any more.
  const [sent, setSent] = useState(false);
  const { sending, failed, send } = useSending();
  const mayAct = useMay("operate");
  const follows = onDeciding(one);

  function close(takeResult: boolean) {
    void send(async () => {
      await closeThread(one.thread_id, takeResult);
      setSent(true);
    });
  }

  return (
    <Ask
      label={`The result of ${one.thread} in ${one.project}`}
      {...(!atThread && {
        way: [
          { label: one.project, address: projectAddress(one.project_id) },
          { label: one.thread, address: threadAddress(one.thread_id) },
        ],
      })}
      since={
        <>
          checked at <Time value={one.since} />
        </>
      }
    >
      <h3>The coordinator checked this result</h3>
      <p>
        What it checked and what it could not check stands in{" "}
        <Link href={runAddress(one.checked_in)}>the answer of its run</Link>.
      </p>
      {mayAct && (
        <>
        <HintedButtons>
          <HintedButton
            disabled={sending || sent}
            onClick={() => {
              close(true);
            }}
            hint={follows.take}
          >
            Take the result
          </HintedButton>
          <HintedButton
            disabled={sending || sent}
            onClick={() => {
              close(false);
            }}
            hint={follows.close}
          >
            Close without the result
          </HintedButton>
        </HintedButtons>
        <p className="hint">
          Both close the thread. When something is missing, give the thread a further task
          instead.
        </p>
        </>
      )}
      {failed !== null && <p role="alert">{failed}</p>}
    </Ask>
  );
}
