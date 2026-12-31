import type { ReactNode } from "react";

import { CHALLENGE_OF_PROOF } from "../api/secondFactor";
import type { SecondFactor, Way } from "../api/secondFactor";
import type { Proof } from "../api/users";
import { Button, Buttons } from "../blocks/Button";
import { Form, Password } from "../blocks/Form";
import { useSecondFactor } from "../live/me";
import { NextTry } from "./NextTry";
import { LONGEST } from "./passwordRule";
import { usePasswordTry } from "./passwordTry";
import { SecondPart } from "./SecondPart";
import { useSecondPart } from "./secondWays";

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
  /** The password stands before the fields, under this label. */
  asksFirst?: string;
  /** The fields before the password, or a sentence that says what follows. */
  children?: ReactNode;
}

/**
 * A form for what lasts longer than a session. It asks for the own password again, so that
 * nobody who finds an open page can make a lasting way in. Whoever has a second factor shows
 * it too.
 */
export function ProofForm(props: Props) {
  const { label, button, send, cancel, risk = false, asksFirst, children } = props;
  const { password, setPassword, failed, refused, wait, busy, submit } = usePasswordTry();
  const second = useSecondPart(waysOf(useSecondFactor().data), CHALLENGE_OF_PROOF);
  const own = (
    <Password
      label={asksFirst ?? "Your own password"}
      which="current"
      hint={asksFirst === undefined ? "It shows that it is you who does this." : undefined}
      value={password}
      change={setPassword}
      required
      maxLength={LONGEST}
    />
  );
  return (
    <Form
      label={label}
      send={() => {
        submit(async (given) => send({ password: given, ...(await second.give()) }));
      }}
    >
      {asksFirst !== undefined && own}
      {children}
      {asksFirst === undefined && own}
      <SecondPart part={second} refused={refused} />
      {failed !== null && !second.switched && <p role="alert">{failed}</p>}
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

/** The ways to show the second factor that the user has. None while that is not known. */
function waysOf(factors: SecondFactor | null): Way[] {
  if (factors === null) return [];
  const ways: Way[] = [];
  if (factors.devices.length > 0) ways.push("passkey");
  if (factors.apps.length > 0) ways.push("code");
  if (factors.recovery_codes_left > 0) ways.push("recovery_code");
  return ways;
}
