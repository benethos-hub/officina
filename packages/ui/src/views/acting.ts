import { useEffect, useRef, useState } from "react";

import { RefusedError } from "../api/post";
import { sayDone } from "./doneLast";
import { useSending } from "./sending";

/** What the page says of something that a person did. */
interface Said {
  words: string;
  /** The points whose newest decision it was. A person can take that back. */
  points?: number[];
}

interface Acting {
  /** A request is under way, or it was done and the card is about to go away. */
  busy: boolean;
  /** Why the last one failed, or null. */
  failed: string | null;
  /** Do something. What it returns is said on the page. */
  act: (request: () => Promise<Said>) => void;
}

/**
 * Do something in a card that goes away with it. `about` is what the card shows, as it was
 * loaded. When that is loaded again and the card is still there, it can be used again.
 *
 * The first decision on a point holds. When somebody else was faster, the server says what
 * was decided. The card goes away then too, maybe before the answer is there. So the page
 * says it in its place.
 */
export function useActing(about: object): Acting {
  const { sending, failed, send } = useSending();
  const [done, setDone] = useState<object | null>(null);
  const card = useRef<{ there: boolean; refusal: string | null }>({
    there: false,
    refusal: null,
  });

  useEffect(() => {
    const { current } = card;
    const address = window.location.hash;
    current.there = true;
    return () => {
      current.there = false;
      const isSamePage = window.location.hash === address;
      if (isSamePage && current.refusal !== null) sayDone(current.refusal);
    };
  }, []);

  function act(request: () => Promise<Said>) {
    const { current } = card;
    const address = window.location.hash;
    // Whoever went on to another page is told nothing there.
    const say = (words: string, points?: number[]) => {
      if (window.location.hash === address) sayDone(words, points);
    };
    current.refusal = null;
    void send(async () => {
      try {
        const { words, points } = await request();
        setDone(about);
        say(words, points);
      } catch (error) {
        if (error instanceof RefusedError) {
          current.refusal = error.message;
          if (!current.there) say(error.message);
        }
        throw error;
      }
    });
  }

  return { busy: sending || done === about, failed, act };
}
