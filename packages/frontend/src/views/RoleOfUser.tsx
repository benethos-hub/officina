import { useState } from "react";

import { giveRole } from "../api/users";
import { Button } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { ProofForm } from "./ProofForm";
import { isAdministrator } from "./role";
import type { OfUser } from "./UserView";

/** Whether a user is an administrator, with a way to change that. */
export function RoleOfUser({ user, own, changed }: OfUser) {
  const [changing, setChanging] = useState(false);
  const close = () => {
    setChanging(false);
  };
  const administrator = isAdministrator(user);
  return (
    <Card
      title="Administrator"
      tools={
        !changing &&
        !own && (
          <Button
            small
            aria-label="Change whether this is an administrator"
            onClick={() => {
              setChanging(true);
            }}
          >
            Change
          </Button>
        )
      }
    >
      <p>
        {administrator
          ? "Yes. An administrator makes, changes and removes users and reads the record."
          : "No. This user works in their own projects and in those shared with them for" +
              " writing, and does not manage users."}
      </p>
      {changing && (
        <ProofForm
          label="Change whether this is an administrator"
          button={
            administrator ? "Remove them as an administrator" : "Make them an administrator"
          }
          cancel={close}
          send={async (proof) => {
            await giveRole(user.id, administrator ? "user" : "administrator", proof);
            close();
            changed();
          }}
        />
      )}
      <p className="hint">
        {own ? "Nobody changes this for themselves." : "A change counts at once."}
      </p>
    </Card>
  );
}
