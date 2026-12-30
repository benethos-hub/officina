// The beginning of a text that the server hands out as a file.

import { useEffect, useState } from "react";

import { ask } from "../api/ask";

export interface Beginning {
  text: string;
  /** That is all of it. */
  whole: boolean;
}

/**
 * Read a text up to a number of bytes and give the rest of the request up. Null stands for
 * a file that holds no text, whatever its name says.
 */
export async function readBeginning(
  address: string,
  most: number,
  signal: AbortSignal,
): Promise<Beginning | null> {
  const answer = await ask(address, { signal });
  if (!answer.ok || answer.body === null) return null;
  const reader = answer.body.getReader();
  // A character can lie in two parts, so one decoder reads them all.
  const decoder = new TextDecoder();
  let text = "";
  let left = most;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return asText(text + decoder.decode(), true);
    text += decoder.decode(value.subarray(0, left), { stream: true });
    if (value.length > left) {
      await reader.cancel();
      return asText(text, false);
    }
    left -= value.length;
  }
}

function asText(text: string, whole: boolean): Beginning | null {
  return text.includes("\0") ? null : { text, whole };
}

/**
 * The beginning of a text, or null while it loads. An address of null is not asked yet.
 * `failed` says that there is nothing to show.
 */
export function useBeginning(
  address: string | null,
  most: number,
): { beginning: Beginning | null; failed: boolean } {
  const [read, setRead] = useState<{ from: string; beginning: Beginning | null } | null>(
    null,
  );
  useEffect(() => {
    if (address === null) return undefined;
    const ended = new AbortController();
    const keep = (beginning: Beginning | null) => {
      if (!ended.signal.aborted) setRead({ from: address, beginning });
    };
    readBeginning(address, most, ended.signal).then(keep, () => {
      keep(null);
    });
    return () => {
      ended.abort();
    };
  }, [address, most]);
  // What was read under another address is not shown under this one.
  const isRead = read !== null && read.from === address;
  return {
    beginning: isRead ? read.beginning : null,
    failed: isRead && read.beginning === null,
  };
}
