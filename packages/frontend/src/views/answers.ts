// What the page says about an answer on its way and about the context of an agent.

import type { Agent } from "../api/types";
import type { Answer } from "../live/signs";

const SAID: Record<Exclude<Answer["phase"], "waits">, string> = {
  thinks: "The model thinks",
  writes: "The model writes its answer",
  calls: "The model writes the call of a tool",
};

export function sayAnswer({ phase, seconds, tokens }: Answer): string {
  const time = `${String(Math.floor(seconds / 60))}:${String(seconds % 60).padStart(2, "0")}`;
  if (phase === "waits") {
    return `Waiting for the answer. Nothing has arrived for ${time}.`;
  }
  const size = tokens === 0 ? "" : `, about ${tokens.toLocaleString()} tokens so far`;
  return `${SAID[phase]}, ${time} since the request${size}.`;
}

/** Say how many tokens went to a model and how many came back. */
export function sayTokens(sum: Pick<Agent, "input_tokens" | "output_tokens">): string {
  return `${sum.input_tokens.toLocaleString()} in, ${sum.output_tokens.toLocaleString()} out`;
}

/** Say how full the context is, or null when no answer has told it yet. */
export function sayContext(agent: Agent): string | null {
  const { context_tokens: used, context_window: window } = agent;
  if (used == null) return null;
  if (window == null) return `${used.toLocaleString()} tokens, its size is unknown`;
  const share = (used / window).toLocaleString(undefined, {
    style: "percent",
    maximumFractionDigits: 1,
  });
  return `${used.toLocaleString()} of ${window.toLocaleString()} tokens, ${share}`;
}
