// How the server stands: its workers, its database and its messaging.

import { useEffect, useState } from "react";

import type { StateOfServer } from "../api/ahead";
import { useLoaded } from "./loaded";
import type { Loaded } from "./loaded";

/** How often a page asks again. A worker gives its sign every 30 seconds. */
const EVERY = 30_000;

/**
 * The state of the server. It tells no change of it, so the page asks again from time to
 * time.
 */
export function useStateOfServer(): Loaded<StateOfServer> {
  const [stand, setStand] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => {
      setStand((before) => before + 1);
    }, EVERY);
    return () => {
      clearInterval(timer);
    };
  }, []);
  return useLoaded<StateOfServer>("/api/state", nothing, { stand });
}

function nothing(): boolean {
  return false;
}
