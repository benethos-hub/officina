import { useState } from "react";

import { removeUser, switchOff } from "../api/users";
import { Button, Buttons } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { USERS } from "./address";
import { ProofForm } from "./ProofForm";
import { Removing } from "./Removing";
import { useSending } from "./sending";
import type { OfUser } from "./UserView";

/** Switch a user off, or remove them for good. */
export function EndOfUser({ user, changed }: OfUser) {
  const [asking, setAsking] = useState<"off" | "remove" | null>(null);
  const { sending, failed, send } = useSending();
  const close = () => {
    setAsking(null);
  };
  const off = user.state === "switched_off";
  return (
    <Card title="Switch off or remove">
      <p>
        {off
          ? `${user.name} cannot sign in. The password and the second factor count again when you switch them on.`
          : "Who is switched off cannot sign in, and you can take that back. Who is removed is gone for good."}
      </p>
      {asking === null && (
        <Buttons>
          <Button
            disabled={sending}
            onClick={() => {
              if (!off) {
                setAsking("off");
                return;
              }
              void send(async () => {
                await switchOff(user.id, false);
                changed();
              });
            }}
          >
            {off ? "Switch on again" : "Switch off"}
          </Button>
          <Button
            look="risk"
            onClick={() => {
              setAsking("remove");
            }}
          >
            Remove
          </Button>
        </Buttons>
      )}
      {asking === "off" && (
        <Removing
          question={`Switch ${user.name} off? Their sessions and tokens end. Switching on again does not bring those back.`}
          button={`Switch ${user.name} off`}
          stay="Cancel"
          remove={async () => {
            await switchOff(user.id, true);
            close();
            changed();
          }}
          keep={close}
        />
      )}
      {asking === "remove" && (
        <ProofForm
          label={`Remove ${user.name}`}
          button={`Remove ${user.name}`}
          risk
          cancel={close}
          send={async (proof) => {
            await removeUser(user.id, proof);
            window.location.hash = USERS;
          }}
        >
          <p>
            Remove {user.name} for good? The name, the password, the devices and the tokens are
            deleted. What they did stays, as that of a person who is gone. Nobody can take this
            back.
          </p>
        </ProofForm>
      )}
      {failed !== null && <p role="alert">{failed}</p>}
    </Card>
  );
}
