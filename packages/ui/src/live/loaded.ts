// Something that the server gives, loaded again each time it changed.

import { useEffect, useEffectEvent, useRef, useState } from "react";

import type { Change } from "../api/types";
import { useChanges } from "./changes";

const WAIT_AFTER_FAILURE = 3_000;
/**
 * How the server says that it has no such thing. With the second it refuses what it
 * cannot read: an id of another form, or a filter that is newer than the server. To
 * ask for that again does not help.
 */
const NOT_KNOWN = [404, 422];

export interface Loaded<Data> {
  /** What was loaded last, or null before the first time. */
  data: Data | null;
  /** The server knows no such thing. */
  unknown: boolean;
}

/**
 * Load a path of the API and keep it current.
 *
 * `concerns` says which changes make it out of date. After a lost connection
 * everything is loaded again, since a change can have been missed. When the path
 * changes, as with a filter, what was loaded stays until the new answer is there.
 * With null as its path a page does not know yet what to load.
 *
 * Of some things the server tells no change. A page that learns of one in another way
 * gives a `stand`, and a new one makes what was loaded out of date as well.
 */
export function useLoaded<Data>(
  path: string | null,
  concerns: (change: Change) => boolean,
  stand = 0,
): Loaded<Data> {
  const { connected, listen } = useChanges();
  const [data, setData] = useState<Data | null>(null);
  const [unknown, setUnknown] = useState(false);
  const isConcerned = useEffectEvent(concerns);
  const loadAgain = useRef<(() => void) | null>(null);

  // At first there is nothing to load again. The effect below loads for the first time.
  useEffect(() => {
    loadAgain.current?.();
  }, [stand]);

  useEffect(() => {
    if (!connected || path === null) return;
    const from = path;
    const ended = new AbortController();
    const loading = { now: false, again: false };
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function load() {
      // A change during a load can be missing in what comes back.
      loading.again = loading.now;
      if (loading.now) return;
      loading.now = true;
      try {
        const answer = await fetch(from, { signal: ended.signal });
        const isKnown = !NOT_KNOWN.includes(answer.status);
        if (isKnown && !answer.ok) throw new Error("The server did not give it.");
        const given = isKnown ? ((await answer.json()) as Data) : null;
        // An answer that arrives after the path changed is not shown. So an older
        // answer never takes the place of a newer one.
        if (ended.signal.aborted) return;
        setUnknown(given === null);
        if (given !== null) setData(given);
      } catch {
        if (!ended.signal.aborted) timer = setTimeout(reload, WAIT_AFTER_FAILURE);
      }
      loading.now = false;
      if (loading.again && !ended.signal.aborted) reload();
    }

    function reload() {
      clearTimeout(timer);
      void load();
    }

    const end = listen((change) => {
      if (isConcerned(change)) reload();
    });
    loadAgain.current = reload;
    reload();
    return () => {
      loadAgain.current = null;
      end();
      clearTimeout(timer);
      ended.abort();
    };
  }, [connected, listen, path]);

  return { data, unknown };
}
