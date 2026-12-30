import { useState } from "react";

import { renameUser } from "../api/users";
import { Button, Buttons } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { Form, Input } from "../blocks/Form";
import { page } from "../live/session";
import { useSending } from "./sending";
import { MAX_NAME } from "./userName";
import type { OfUser } from "./UserView";

/** The name of a user, with a way to change it. */
export function NameOfUser({ user, own, changed }: OfUser) {
  const [name, setName] = useState<string | null>(null);
  const { sending, failed, send } = useSending();

  function keep() {
    void send(async () => {
      await renameUser(user.id, (name ?? "").trim());
      // The own name stands on every page.
      if (own) page.beginAnew();
      setName(null);
      changed();
    });
  }

  return (
    <Card
      title="Name"
      tools={
        name === null && (
          <Button
            small
            aria-label="Change the name"
            onClick={() => {
              setName(user.name);
            }}
          >
            Change
          </Button>
        )
      }
    >
      {name === null ? (
        <p>{user.name}</p>
      ) : (
        <Form label="Change the name" send={keep}>
          <Input
            label="Name"
            value={name}
            change={setName}
            short
            required
            maxLength={MAX_NAME}
            pattern=".*\S.*"
            title="A name with at least one character."
            autoComplete="off"
          />
          {failed !== null && <p role="alert">{failed}</p>}
          <Buttons>
            <Button look="main" type="submit" disabled={sending}>
              Keep
            </Button>
            <Button
              onClick={() => {
                setName(null);
              }}
            >
              Cancel
            </Button>
          </Buttons>
        </Form>
      )}
      <p className="hint">
        The user signs in with it, and the pages show it. No model is told the name.
      </p>
    </Card>
  );
}
