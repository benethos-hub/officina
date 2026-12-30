import type { ReactNode } from "react";

import type { Proof } from "../api/users";
import { Button, Buttons } from "../blocks/Button";
import { Form, Password } from "../blocks/Form";
import { NextTry } from "./NextTry";
import { LONGEST } from "./passwordRule";
import { usePasswordTry } from "./passwordTry";

interface Props {
  /** What the form does, for a screen reader. */
  label: string;
  /** The words of the button that sends it. */
  button: string;
  /** Do it with the proof. */
  send: (proof: Proof) => Promise<void>;
  cancel: () => void;
  /** It takes something away. */
  risk?: boolean;
  /** The fields before the password, or a sentence that says what follows. */
  children?: ReactNode;
}

/**
 * A form for what lasts longer than a session. It asks for the own password again, so that
 * nobody who finds an open page can make a lasting way in.
 */
export function ProofForm({ label, button, send, cancel, risk = false, children }: Props) {
  const { password, setPassword, failed, wait, busy, submit } = usePasswordTry();
  return (
    <Form
      label={label}
      send={() => {
        submit((given) => send({ password: given }));
      }}
    >
      {children}
      <Password
        label="Your own password"
        which="current"
        hint="It shows that it is you who does this."
        value={password}
        change={setPassword}
        required
        maxLength={LONGEST}
      />
      {failed !== null && <p role="alert">{failed}</p>}
      <NextTry wait={wait} />
      <Buttons>
        <Button look={risk ? "risk" : "main"} type="submit" disabled={busy}>
          {button}
        </Button>
        <Button onClick={cancel}>Cancel</Button>
      </Buttons>
    </Form>
  );
}
