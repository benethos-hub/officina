import { useEffect, useState } from "react";

import { RefusedError } from "../api/post";
import { useSending } from "./sending";

/** The page counts the time down itself, so it leaves out what the server says on that. */
const TOO_MANY = "Too many wrong tries.";
/** The server refuses a wrong password with the first, and holds a brake with the second. */
const OF_PASSWORD = [403, 429];

interface PasswordTry {
  password: string;
  setPassword: (password: string) => void;
  /** Why the last try failed, or null. */
  failed: string | null;
  /** The seconds until the next try counts. */
  wait: number;
  /** Nothing can be sent now. */
  busy: boolean;
  /** Send a request with the password. */
  submit: (request: (password: string) => Promise<void>) => void;
}

/**
 * Send something with a password that a person enters. A password that was used or refused
 * goes away at once. After too many wrong ones the server says how long to wait.
 */
export function usePasswordTry(): PasswordTry {
  const [password, setPassword] = useState("");
  const [wait, setWait] = useState(0);
  // The last try met the brake. What the server said on it is out of date after the wait.
  const [braked, setBraked] = useState(false);
  const { sending, failed, send } = useSending();

  useEffect(() => {
    if (wait === 0) return undefined;
    const timer = setTimeout(() => {
      setWait(wait - 1);
    }, 1_000);
    return () => {
      clearTimeout(timer);
    };
  }, [wait]);

  function submit(request: (password: string) => Promise<void>) {
    setBraked(false);
    void send(async () => {
      try {
        await request(password);
        setPassword("");
      } catch (error) {
        if (error instanceof RefusedError) {
          if (OF_PASSWORD.includes(error.status)) setPassword("");
          if (error.wait !== null) {
            setWait(error.wait);
            setBraked(true);
          }
        }
        throw error;
      }
    });
  }

  const why = wait > 0 ? TOO_MANY : null;
  return {
    password,
    setPassword,
    failed: braked ? why : failed,
    wait,
    busy: sending || wait > 0,
    submit,
  };
}
