// Something that the server gives, loaded again each time it changed.

import { useEffect, useEffectEvent, useRef, useState } from "react";

import { ask } from "../api/ask";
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

export interface Options<Data> {
  /** A new one makes what was loaded out of date. */
  stand?: number;
  /**
   * How to read the path. It gives null for what the server does not know. `before` is what
   * the same path gave last, or null.
   */
  read?: (path: string, signal: AbortSignal, before: Data | null) => Promise<Data | null>;
  /**
   * Begin with what this path gave last, also to another page, until the new answer is
   * there. That can be out of date. So it is for a number that would come and go, and not
   * for what a form begins with.
   */
  keep?: boolean;
}

/** What each path gave last that keeps it. */
const kept = new Map<string, unknown>();

/** Read a path of the API once. Null means that the server knows no such thing. */
export async function read<Data>(path: string, signal: AbortSignal): Promise<Data | null> {
  const answer = await ask(path, { signal });
  if (NOT_KNOWN.includes(answer.status)) return null;
  if (!answer.ok) throw new Error("The server did not give it.");
  return (await answer.json()) as Data;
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
 *
 * A `read` of its own is a function of a module, so that it stays the same one.
 */
export function useLoaded<Data>(
  path: string | null,
  concerns: (change: Change) => boolean,
  { stand = 0, read: readPath = read<Data>, keep = false }: Options<Data> = {},
): Loaded<Data> {
  const { connected, listen } = useChanges();
  const [data, setData] = useState<Data | null>(() =>
    keep && path !== null ? ((kept.get(path) as Data | undefined) ?? null) : null,
  );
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
    let before: Data | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function load() {
      // A change during a load can be missing in what comes back.
      loading.again = loading.now;
      if (loading.now) return;
      loading.now = true;
      try {
        const given = await readPath(from, ended.signal, before);
        // An answer that arrives after the path changed is not shown. So an older
        // answer never takes the place of a newer one.
        if (ended.signal.aborted) return;
        before = given;
        setUnknown(given === null);
        if (keep) kept.set(from, given);
        if (given !== null || keep) setData(given);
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
  }, [connected, listen, path, readPath, keep]);

  return { data, unknown };
}
