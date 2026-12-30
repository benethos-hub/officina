import { useState } from "react";

import { markAdministrator } from "../api/users";
import { Button } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { ProofForm } from "./ProofForm";
import type { OfUser } from "./UserView";

/** Whether a user is an administrator, with a way to change that. */
export function MarkOfUser({ user, own, changed }: OfUser) {
  const [changing, setChanging] = useState(false);
  const close = () => {
    setChanging(false);
  };
  const { administrator } = user;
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
          : "No. This user works in all projects and does not manage users."}
      </p>
      {changing && (
        <ProofForm
          label="Change whether this is an administrator"
          button={administrator ? "Take the mark away" : "Make them an administrator"}
          cancel={close}
          send={async (proof) => {
            await markAdministrator(user.id, !administrator, proof);
            close();
            changed();
          }}
        />
      )}
      <p className="hint">
        {own ? "Nobody takes the mark from themselves." : "A change counts at once."}
      </p>
    </Card>
  );
}
