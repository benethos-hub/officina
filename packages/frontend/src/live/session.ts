// Who is signed in, for every page of the interface.

import { createContext, use, useCallback, useEffect, useState } from "react";

import { onSignInNeeded, signedInAnew } from "../api/ask";
import { notePerson, watchPerson } from "../api/person";
import { readSession } from "../api/session";
import type { Standing, User } from "../api/session";

const WAIT_AFTER_FAILURE = 3_000;

/** The user, or null at a server that asks nobody to sign in. */
export const UserContext = createContext<User | null>(null);

export function useUser(): User | null {
  return use(UserContext);
}

/** What a person has to do before they get on. */
export type Asked = Exclude<Standing, { at: "in" | "open" }>;

export interface Entry {
  /** Who came in, or null while nobody did. Whoever is in stays when the session ends. */
  inside: { user: User | null } | null;
  asked: Asked | null;
  /** The server does not answer. It is asked again. */
  unreachable: boolean;
  /** Go on with what the server said to a step of the sign-in. */
  goOn: (standing: Standing) => void;
  /** Ask the server anew how the browser stands. */
  look: () => void;
}

/** Begin the whole page anew. Nothing of the user before stays in it. */
export const page = {
  beginAnew() {
    window.location.reload();
  },
};

/** Keep how the browser stands with the server. The entrance of the interface calls it. */
export function useEntry(): Entry {
  const [inside, setInside] = useState<Entry["inside"]>(null);
  const [asked, setAsked] = useState<Asked | null>(null);
  const [unreachable, setUnreachable] = useState(false);
  const [looks, setLooks] = useState(0);
  const isInside = inside !== null;
  const userId = inside?.user?.id;

  const goOn = useCallback(
    (standing: Standing) => {
      if (standing.at === "first_password" || standing.at === "out") {
        setAsked(standing);
        return;
      }
      const user = standing.at === "in" ? standing.user : null;
      if (isInside && user?.id !== userId) {
        page.beginAnew();
        return;
      }
      setInside({ user });
      setAsked(null);
      signedInAnew();
    },
    [isInside, userId],
  );

  useEffect(watchPerson, []);

  useEffect(() => {
    if (isInside) return undefined;
    const ended = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    readSession(ended.signal).then(
      (standing) => {
        if (ended.signal.aborted) return;
        setUnreachable(false);
        goOn(standing);
      },
      () => {
        if (ended.signal.aborted) return;
        setUnreachable(true);
        timer = setTimeout(() => {
          setLooks((before) => before + 1);
        }, WAIT_AFTER_FAILURE);
      },
    );
    return () => {
      ended.abort();
      clearTimeout(timer);
    };
  }, [isInside, looks, goOn]);

  useEffect(() => {
    if (!isInside) return undefined;
    return onSignInNeeded(() => {
      // A step of a new sign-in that is under way stays.
      setAsked((before) => before ?? { at: "out", users_exist: true });
    });
  }, [isInside]);

  // The tabs of a browser share one session. In another one it can have ended, or somebody
  // else can have signed in there.
  useEffect(() => {
    if (userId === undefined) return undefined;
    let ended = new AbortController();
    function onReturn() {
      if (document.visibilityState !== "visible") return;
      notePerson();
      ended.abort();
      ended = new AbortController();
      const { signal } = ended;
      readSession(signal).then(
        (standing) => {
          if (!signal.aborted) goOn(standing);
        },
        // The page tells by itself that the server is gone.
        () => undefined,
      );
    }
    document.addEventListener("visibilitychange", onReturn);
    window.addEventListener("focus", onReturn);
    return () => {
      ended.abort();
      document.removeEventListener("visibilitychange", onReturn);
      window.removeEventListener("focus", onReturn);
    };
  }, [userId, goOn]);

  const look = useCallback(() => {
    setLooks((before) => before + 1);
  }, []);
  return { inside, asked, unreachable, goOn, look };
}
