// How far the answers of the models are that are on their way.

import { createContext, use, useEffect, useState } from "react";

import type { RequestAtWork } from "../api/types";

/** The worker sends a sign every few seconds. After this time it is lost. */
const LASTS = 30_000;

interface Kept {
  sign: RequestAtWork;
  /** When it came, by the clock of the browser. */
  came: number;
}

/** The newest sign of each agent whose request is not over. */
export type Signs = ReadonlyMap<string, Kept>;

export const NO_SIGNS: Signs = new Map();
export const SignsContext = createContext(NO_SIGNS);

export function withSign(signs: Signs, sign: RequestAtWork): Signs {
  const changed = new Map(signs);
  if (sign.phase === null) changed.delete(sign.agent_id);
  else changed.set(sign.agent_id, { sign, came: Date.now() });
  return changed;
}

export interface Answer {
  phase: NonNullable<RequestAtWork["phase"]>;
  /** Since the request was sent. It goes on between two signs. */
  seconds: number;
  tokens: number;
}

/** How far the answer to an agent is, or null when nothing is known about it. */
export function useAnswer(agentId: string): Answer | null {
  const kept = use(SignsContext).get(agentId);
  const [now, setNow] = useState(() => Date.now());
  const runs = kept !== undefined;

  useEffect(() => {
    if (!runs) return;
    const timer = setInterval(() => {
      setNow(Date.now());
    }, 1_000);
    return () => {
      clearInterval(timer);
    };
  }, [runs]);

  if (kept === undefined || kept.sign.phase === null) return null;
  // The clock of the page can be a moment behind a sign that just came.
  const age = Math.max(0, now - kept.came);
  if (age >= LASTS) return null;
  const { phase, seconds, tokens } = kept.sign;
  return { phase, tokens, seconds: seconds + Math.floor(age / 1_000) };
}
