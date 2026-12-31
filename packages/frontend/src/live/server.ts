// How the server stands: its workers, its database and its messaging.

import { useEffect, useState } from "react";

import type { Configuration } from "../api/types";
import type { ServerState } from "../api/types";
import { useLoaded } from "./loaded";
import type { Loaded } from "./loaded";

/** How often a page asks again. A worker gives its sign every 30 seconds. */
const EVERY = 30_000;

/**
 * The state of the server. It tells no change of it, so the page asks again from time to
 * time.
 */
export function useStateOfServer(): Loaded<ServerState> {
  const [stand, setStand] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => {
      setStand((before) => before + 1);
    }, EVERY);
    return () => {
      clearInterval(timer);
    };
  }, []);
  return useLoaded<ServerState>("/api/state", nothing, { stand });
}

function nothing(): boolean {
  return false;
}

/**
 * The types, the workflows and the checks that the server read when it started, or null
 * before the load and at a server that does not hand them out.
 */
export function useConfigRead(): Configuration | null {
  return useLoaded<Configuration>("/api/config", nothing).data;
}
