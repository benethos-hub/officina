import { useState } from "react";

import { RefusedError } from "../api/post";

interface Sending {
  /** A request is under way. */
  sending: boolean;
  /** Why the last one failed, or null. */
  failed: string | null;
  /** Send something. What follows from it belongs into the same function. */
  send: (request: () => Promise<void>) => Promise<void>;
}

/** Say that a request to change something is under way, and why it failed. */
export function useSending(): Sending {
  const [sending, setSending] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);

  async function send(request: () => Promise<void>) {
    setSending(true);
    setFailed(null);
    try {
      await request();
    } catch (error) {
      setFailed(
        error instanceof RefusedError ? error.message : "The server cannot be reached.",
      );
    }
    setSending(false);
  }

  return { sending, failed, send };
}
