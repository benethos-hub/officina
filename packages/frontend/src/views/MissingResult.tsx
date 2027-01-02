import { useState } from "react";

import type { ResultNotThere } from "../api/types";
import { Ask } from "../blocks/Ask";
import { HintedButton, HintedButtons } from "../blocks/Button";
import { bringIn, leaveResult } from "../live/threads";
import { useMay } from "./access";
import { projectAddress, threadAddress } from "./address";
import { onLeaving, wayOnceMore, wordsOfMissing } from "./result";
import { useSending } from "./sending";
import { AgentSays } from "./ThreadResult";
import { Time } from "./Time";

/**
 * A result that somebody took and that is not where it was to go, among what waits for a
 * person. It says why, as the page of its thread does. The person asks for it once more or
 * leaves it on the branch of its thread.
 */
export function MissingResult({ one }: { one: ResultNotThere }) {
  // The entry goes away when the server says that it does not wait any more.
  const [sent, setSent] = useState(false);
  const { sending, failed, send } = useSending();
  const mayAct = useMay("operate");
  const result = { state: one.result_state, reason: one.reason };
  const words = wordsOfMissing(result, one.git_server);
  const way = wayOnceMore(result, one.git_server);

  function decide(done: (id: string) => Promise<void>) {
    void send(async () => {
      await done(one.thread_id);
      setSent(true);
    });
  }

  return (
    <Ask
      label={`The result of ${one.thread} in ${one.project}`}
      way={[
        { label: one.project, address: projectAddress(one.project_id) },
        { label: one.thread, address: threadAddress(one.thread_id) },
      ]}
      since={
        <>
          asked for at <Time value={one.since} />
        </>
      }
    >
      <h3>
        {one.reason === "remote_silent"
          ? "Nobody knows whether the result arrived"
          : "The result did not arrive"}
      </h3>
      <p>{words.long}</p>
      {one.said !== null && <AgentSays said={one.said} />}
      {mayAct && (
        <HintedButtons>
          <HintedButton
            disabled={sending || sent}
            onClick={() => {
              decide(bringIn);
            }}
            hint={way.follows}
          >
            {way.button}
          </HintedButton>
          <HintedButton
            disabled={sending || sent}
            onClick={() => {
              decide(leaveResult);
            }}
            hint={onLeaving(one.git_server)}
          >
            Leave it on its branch
          </HintedButton>
        </HintedButtons>
      )}
      {failed !== null && <p role="alert">{failed}</p>}
    </Ask>
  );
}
