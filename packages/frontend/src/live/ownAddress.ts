// An address of the page itself for a file, as a viewer in the browser needs it.

import { useEffect, useState } from "react";

import { ask } from "../api/ask";

/**
 * Load a file and give it an address of its own for as long as somebody looks at it. It has
 * the type that the page names, whatever the file says of itself. Null means that it could
 * not be loaded, and undefined that it is on its way.
 */
export function useOwnAddress(address: string, type: string): string | null | undefined {
  const [loaded, setLoaded] = useState<{ from: string; own: string | null } | null>(null);
  useEffect(() => {
    const ended = new AbortController();
    const made: string[] = [];
    async function load() {
      const answer = await ask(address, { signal: ended.signal });
      const content = answer.ok ? await answer.arrayBuffer() : null;
      if (ended.signal.aborted) return;
      const own =
        content === null ? null : URL.createObjectURL(new Blob([content], { type }));
      if (own !== null) made.push(own);
      setLoaded({ from: address, own });
    }
    load().catch(() => {
      if (!ended.signal.aborted) setLoaded({ from: address, own: null });
    });
    return () => {
      ended.abort();
      // The browser keeps the file for as long as its address is there.
      for (const own of made) URL.revokeObjectURL(own);
    };
  }, [address, type]);
  return loaded?.from === address ? loaded.own : undefined;
}
