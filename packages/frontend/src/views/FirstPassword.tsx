import { useState } from "react";

import { setFirstPassword } from "../api/session";
import type { Standing } from "../api/session";
import { Button, Buttons } from "../blocks/Button";
import { Form, Password } from "../blocks/Form";
import { LONGEST, SHORTEST, sayLength } from "./passwordRule";
import { useSending } from "./sending";

/** Set a password in place of the one-time one that a person signed in with. */
export function FirstPassword({ done }: { done: (standing: Standing) => void }) {
  const [password, setPassword] = useState("");
  const { sending, failed, send } = useSending();
  return (
    <Form
      label="Set a password"
      send={() => {
        void send(async () => {
          done(await setFirstPassword(password));
        });
      }}
    >
      <Password
        label="New password"
        which="new"
        hint={sayLength(password)}
        value={password}
        change={setPassword}
        required
        minLength={SHORTEST}
        maxLength={LONGEST}
      />
      {failed !== null && <p role="alert">{failed}</p>}
      <Buttons>
        <Button look="main" type="submit" disabled={sending}>
          Set the password
        </Button>
      </Buttons>
    </Form>
  );
}
