import { useState } from "react";

import { renameUser } from "../api/users";
import { Button } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { Input } from "../blocks/Form";
import { page } from "../live/session";
import { ProofForm } from "./ProofForm";
import { MAX_NAME } from "./userName";
import type { OfUser } from "./UserView";

/** The name of a user, with a way to change it. */
export function NameOfUser({ user, own, changed }: OfUser) {
  const [name, setName] = useState<string | null>(null);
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
        <ProofForm
          label="Change the name"
          button="Keep"
          cancel={() => {
            setName(null);
          }}
          send={async (proof) => {
            await renameUser(user.id, name.trim(), proof);
            // The own name stands on every page.
            if (own) page.beginAnew();
            setName(null);
            changed();
          }}
        >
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
        </ProofForm>
      )}
      <p className="hint">
        The user signs in with it, and the pages show it. No model is told the name.
      </p>
    </Card>
  );
}
