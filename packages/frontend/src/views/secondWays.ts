import { useState } from "react";

import { HERE, placeOfPasskeys } from "../api/passkey";
import { askDevice } from "../api/secondFactor";
import type { Second, Way } from "../api/secondFactor";

export interface SecondPartState {
  /** The ways that a person can take at this browser. */
  ways: Way[];
  /** The one that is taken now, or null when there is none. */
  way: Way | null;
  take: (way: Way) => void;
  /** A person took this way and did not just find it there. Its field takes the focus. */
  taken: boolean;
  /** The code that a person wrote. */
  code: string;
  setCode: (code: string) => void;
  /** A person took another way since the last try. What failed then says nothing of this one. */
  switched: boolean;
  /** Get what the server needs. A passkey asks the device now. Undefined without a way. */
  give: () => Promise<Second | undefined>;
}

/**
 * Keep which second factor a person shows and what they wrote. The ways are those that the
 * server names. `challenge` is where it says what a passkey has to answer to.
 */
export function useSecondPart(named: readonly Way[], challenge: string): SecondPartState {
  const [taken, setTaken] = useState<Way | null>(null);
  const [code, setCode] = useState("");
  const [switched, setSwitched] = useState(false);
  const ways = named.filter((way) => way !== "passkey" || placeOfPasskeys() === HERE);
  const way = taken !== null && ways.includes(taken) ? taken : (ways[0] ?? null);
  return {
    ways,
    way,
    take: (next) => {
      setTaken(next);
      setSwitched(true);
      setCode("");
    },
    taken: taken !== null,
    code,
    setCode,
    switched,
    give: async () => {
      setSwitched(false);
      if (way === null) return undefined;
      if (way === "passkey") return { passkey: await askDevice(challenge) };
      // A code counts once, so it does not stay for another try.
      setCode("");
      const written = code.replace(/\s/g, "");
      return way === "code" ? { code: written } : { recovery_code: written };
    },
  };
}
