import { useEffect, useState } from "react";

import { RefusedError } from "../api/post";
import { signIn } from "../api/session";
import type { Standing } from "../api/session";
import { Button, Buttons } from "../blocks/Button";
import { Form, Input, Password } from "../blocks/Form";
import { useSending } from "./sending";

interface Props {
  /** The user who was signed in before. Without one the form asks for the name. */
  name?: string | undefined;
  /** Called with what the server said, when it took the name and the password. */
  done: (standing: Standing) => void;
}

/** The first step of the sign-in: a name and a password. */
export function SignInForm({ name: known, done }: Props) {
  const [name, setName] = useState(known ?? "");
  const [password, setPassword] = useState("");
  const [wait, setWait] = useWait();
  const { sending, failed, send } = useSending();

  function submit() {
    void send(async () => {
      try {
        done(await signIn(name.trim(), password));
      } catch (error) {
        setPassword("");
        if (error instanceof RefusedError && error.wait !== null) setWait(error.wait);
        throw error;
      }
    });
  }

  return (
    <Form label="Sign in" send={submit}>
      {known === undefined && (
        <Input
          label="Name"
          value={name}
          change={setName}
          required
          maxLength={60}
          autoComplete="username"
          autoCapitalize="none"
          spellCheck={false}
        />
      )}
      <Password
        label="Password"
        which="current"
        value={password}
        change={setPassword}
        required
        maxLength={256}
      />
      {failed !== null && <p role="alert">{failed}</p>}
      {wait > 0 && (
        <p className="hint">
          The next try counts in {wait} {wait === 1 ? "second" : "seconds"}.
        </p>
      )}
      <Buttons>
        <Button look="main" type="submit" disabled={sending || wait > 0}>
          Sign in
        </Button>
      </Buttons>
    </Form>
  );
}

/** Seconds that count down to zero. */
function useWait(): [number, (seconds: number) => void] {
  const [left, setLeft] = useState(0);
  useEffect(() => {
    if (left === 0) return undefined;
    const timer = setTimeout(() => {
      setLeft(left - 1);
    }, 1_000);
    return () => {
      clearTimeout(timer);
    };
  }, [left]);
  return [left, setLeft];
}
