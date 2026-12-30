// What belongs to the user who is signed in.

import { ME_PATH } from "../api/me";
import type { Me, OwnSession, Token } from "../api/me";
import { useLoaded } from "./loaded";
import type { Loaded } from "./loaded";

/** The server tells no change of these. A page loads them again after its own changes. */
const never = () => false;

export function useMe(stand: number): Loaded<Me> {
  return useLoaded<Me>(ME_PATH, never, { stand });
}

export function useOwnSessions(stand: number): Loaded<{ sessions: OwnSession[] }> {
  return useLoaded<{ sessions: OwnSession[] }>(`${ME_PATH}/sessions`, never, { stand });
}

export function useTokens(stand: number): Loaded<{ tokens: Token[] }> {
  return useLoaded<{ tokens: Token[] }>(`${ME_PATH}/tokens`, never, { stand });
}
