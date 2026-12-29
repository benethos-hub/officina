// What changes in the lists of the server, over one connection for the page.

import { createContext, use, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";

import type { Change } from "../api/types";
import { connect } from "./live";

type Listener = (change: Change) => void;

interface Changes {
  connected: boolean;
  /** Call a function with each change, until the returned one is called. */
  listen: (listener: Listener) => () => void;
}

const Context = createContext<Changes>({
  connected: false,
  listen: () => () => undefined,
});

export function ChangesProvider({ children }: { children: ReactNode }) {
  const [connected, setConnected] = useState(false);
  const [listeners] = useState(() => new Set<Listener>());

  useEffect(
    () =>
      connect(() => "/api/live/changes", {
        opened() {
          setConnected(true);
        },
        message(data) {
          for (const listener of listeners) listener(data as Change);
        },
        lost() {
          setConnected(false);
        },
      }),
    [listeners],
  );

  const changes = useMemo(
    () => ({
      connected,
      listen(listener: Listener) {
        listeners.add(listener);
        return () => {
          listeners.delete(listener);
        };
      },
    }),
    [connected, listeners],
  );
  return <Context value={changes}>{children}</Context>;
}

export function useChanges(): Changes {
  return use(Context);
}
