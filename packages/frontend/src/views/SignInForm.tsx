import { useState } from "react";

import { signIn } from "../api/session";
import type { Standing } from "../api/session";
import { Button, Buttons } from "../blocks/Button";
import { Form, Input, Password } from "../blocks/Form";
import { NextTry } from "./NextTry";
import { LONGEST } from "./passwordRule";
import { usePasswordTry } from "./passwordTry";
import { MAX_NAME } from "./userName";

interface Props {
  /** The user who was signed in before. Without one the form asks for the name. */
  name?: string | undefined;
  /** Called with what the server said, when it took the name and the password. */
  done: (standing: Standing) => void;
}

/** The first step of the sign-in: a name and a password. */
export function SignInForm({ name: known, done }: Props) {
  const [name, setName] = useState(known ?? "");
  const { password, setPassword, failed, wait, busy, submit } = usePasswordTry();
  return (
    <Form
      label="Sign in"
      send={() => {
        submit(async (given) => {
          done(await signIn(name.trim(), given));
        });
      }}
    >
      {known === undefined && (
        <Input
          label="Name"
          value={name}
          change={setName}
          required
          maxLength={MAX_NAME}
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
        maxLength={LONGEST}
      />
      {failed !== null && <p role="alert">{failed}</p>}
      <NextTry wait={wait} />
      <Buttons>
        <Button look="main" type="submit" disabled={busy}>
          Sign in
        </Button>
      </Buttons>
    </Form>
  );
}
