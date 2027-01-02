import { useState } from "react";

import { removeUser, switchOff, switchOn } from "../api/users";
import { Button, Buttons } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { USERS } from "./address";
import { fromHere } from "./fromHere";
import { NextOwner } from "./NextOwner";
import { ProofForm } from "./ProofForm";
import { Removing } from "./Removing";
import type { OfUser } from "./UserView";

/** Switch a user off, or remove them for good. */
export function EndOfUser({ user, changed }: OfUser) {
  const [asking, setAsking] = useState<"off" | "on" | "remove" | null>(null);
  const close = () => {
    setAsking(null);
  };
  const [nextOwner, setNextOwner] = useState("");
  const owns = user.projects > 0;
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
            onClick={() => {
              setAsking(off ? "on" : "off");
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
          question={`Switch ${user.name} off? Their sessions and tokens end. The chats that they shared go out of sight until they are switched on again. Sessions and tokens do not come back then.`}
          button={`Switch ${user.name} off`}
          stay="Cancel"
          remove={async () => {
            await switchOff(user.id);
            close();
            changed();
          }}
          keep={close}
        />
      )}
      {asking === "on" && (
        <ProofForm
          label={`Switch ${user.name} on again`}
          button={`Switch ${user.name} on`}
          cancel={close}
          send={async (proof) => {
            await switchOn(user.id, proof);
            close();
            changed();
          }}
        />
      )}
      {asking === "remove" && (
        <ProofForm
          label={`Remove ${user.name}`}
          button={`Remove ${user.name}`}
          risk
          cancel={close}
          send={async (proof) => {
            const go = fromHere();
            try {
              await removeUser(user.id, proof, owns ? nextOwner : null);
            } catch (error) {
              // The user can have got a project since, or have given the last one away.
              changed();
              throw error;
            }
            go(USERS);
          }}
        >
          <p>
            Remove {user.name} for good? The name, the password, the devices and the tokens are
            deleted. What they did stays, as that of a person who is gone. Their chats go out
            of sight, the shared ones too. Nobody can take this back.
          </p>
          {owns && (
            <>
              <p>
                {user.name} owns {user.projects === 1 ? "one project" : `${String(user.projects)} projects`},
                those in the archive included. One user gets what they own. A project loses the
                credential for its Git server. If its repository is private, the next run fails
                until somebody enters a new one.
              </p>
              <NextOwner
                label="Who gets the projects"
                before={user.id}
                picked={nextOwner}
                pick={setNextOwner}
              />
            </>
          )}
        </ProofForm>
      )}
    </Card>
  );
}
