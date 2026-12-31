// Where the files of a project lie. Every field of a page that takes files with a text
// asks for it. All fields of one project share one request.

import { useEffect, useState } from "react";

import type { FilePlace, Project } from "../api/types";
import { useChanges } from "./changes";
import { read } from "./loaded";

interface Followed {
  place: FilePlace | null;
  /** How many fields follow the project. */
  fields: number;
  loading: boolean;
  again: boolean;
  /** Ends the listening for changes of the project. */
  end: () => void;
  told: Set<() => void>;
}

const followed = new Map<string, Followed>();

async function load(id: string, one: Followed) {
  // A change during a load can be missing in what comes back.
  one.again = one.loading;
  if (one.loading) return;
  one.loading = true;
  try {
    const path = `/api/projects/${encodeURIComponent(id)}`;
    const project = await read<Project>(path, new AbortController().signal);
    one.place = project?.files_at ?? null;
    for (const tell of one.told) tell();
  } catch {
    // It stays as it was. The server refuses a file that cannot go along.
  }
  one.loading = false;
  if (one.again && one.fields > 0) void load(id, one);
}

/** The place that a field knows, with the project that it is the place of. */
interface Known {
  id: string;
  place: FilePlace | null;
}

/**
 * Say where the files of a project lie, or null while that is not known and outside of
 * a project. A change of the settings of the project is followed.
 */
export function useFilePlace(id: string | null): FilePlace | null {
  const { connected, listen } = useChanges();
  const [known, setKnown] = useState<Known | null>(null);

  useEffect(() => {
    if (id === null || !connected) return undefined;
    let one = followed.get(id);
    if (one === undefined) {
      const first: Followed = {
        place: null,
        fields: 0,
        loading: false,
        again: false,
        end: listen((change) => {
          if (change.what === "project" && change.project_id === id) void load(id, first);
        }),
        told: new Set(),
      };
      followed.set(id, first);
      void load(id, first);
      one = first;
    }
    const mine = one;
    const tell = () => {
      setKnown({ id, place: mine.place });
    };
    mine.fields += 1;
    mine.told.add(tell);
    // A field that comes later learns what the first one was told.
    if (mine.place !== null) queueMicrotask(tell);
    return () => {
      mine.told.delete(tell);
      mine.fields -= 1;
      if (mine.fields > 0) return;
      // The next page asks anew. So nothing here is older than a page.
      mine.end();
      if (followed.get(id) === mine) followed.delete(id);
    };
  }, [id, connected, listen]);

  // What was known of another project says nothing about this one.
  return known?.id === id ? known.place : null;
}
