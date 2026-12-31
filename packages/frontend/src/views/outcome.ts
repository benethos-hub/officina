// How an agent ended that the server asked to bring a result in, to check that or to
// open a request to merge.

import type { Event } from "../api/types";

type Finished = Extract<Event, { kind: "agent_finished" }>;
export type Outcome = NonNullable<Finished["data"]["outcome"]>;
type Joined = Extract<Outcome, { kind: "joining" }>;
type Checked = Extract<Outcome, { kind: "check" }>;
type Requested = Extract<Outcome, { kind: "request_to_merge" }>;

const TESTS: Record<Joined["tests"], string> = {
  passed: "The tests passed.",
  failed: "A test failed.",
  not_run: "There are tests, and they could not run.",
  none: "The project has no tests.",
};

const CHECKED: Record<Checked["verdict"], string> = {
  yes: "It found that both were brought together right.",
  no: "It found something wrong in how both were brought together.",
  unsure: "It could not say whether both were brought together right.",
};

const MISSING: Record<NonNullable<Requested["missing"]>, string> = {
  no_request: "The remote has no request to merge for this work.",
  not_pushed: "The branch is not at the remote with this work.",
  remote_silent: "The remote did not say whether it has the work.",
  made_before: "The remote had a request to merge for this work already. This run made none.",
  target_refused: "The branch to merge into has a name that is not used in a command.",
};

/** Say what the server acts on. The words of the agent stand beside it. */
export function sayOutcome(outcome: Outcome): string {
  if (outcome.kind === "check") return CHECKED[outcome.verdict];
  if (outcome.kind === "request_to_merge") return sayRequested(outcome);
  const both = "the result of the thread and the start of the project";
  if (!outcome.start_is_in) return `It could not bring ${both} together.`;
  return `It brought ${both} together. ${TESTS[outcome.tests]}`;
}

/** Git does not say whether a request is still open. So no text says it either. */
function sayRequested({ missing, number }: Requested): string {
  if (missing !== null) return MISSING[missing];
  if (number === null) return "The branch is at the remote.";
  return `Request to merge ${number.toString()} is at the remote.`;
}
