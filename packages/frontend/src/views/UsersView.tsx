import { useState } from "react";

import { makeUser } from "../api/users";
import type { Account, OneTime } from "../api/users";
import { Button } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { Chip } from "../blocks/Chip";
import type { Look } from "../blocks/Chip";
import { Check, Input } from "../blocks/Form";
import { LongList, useSoFar } from "../blocks/LongList";
import { None, Page, Section, Sheet } from "../blocks/Page";
import { Row, Rows } from "../blocks/Rows";
import { useUser } from "../live/session";
import { useAccounts } from "../live/users";
import { userAddress } from "./address";
import { OneTimePassword } from "./OneTimePassword";
import { ProofForm } from "./ProofForm";
import { isAdministrator } from "./role";
import { Time } from "./Time";
import { MAX_NAME } from "./userName";
import { ForAdministrators, UsersHead } from "./UsersHead";

/** The users of the server, with a way to make one. */
export function UsersView() {
  return (
    <ForAdministrators>
      <Users />
    </ForAdministrators>
  );
}

function Users() {
  const [stand, setStand] = useState(0);
  const [making, setMaking] = useState(false);
  const { data, unknown } = useAccounts(stand);
  const users = data?.users ?? [];
  const soFar = useSoFar({ all: data === null ? null : users.length });
  const own = useUser().id;
  return (
    <Page>
      <UsersHead open="users" count={users.length}>
        <Button
          look="main"
          aria-expanded={making}
          onClick={() => {
            setMaking(!making);
          }}
        >
          New user
        </Button>
      </UsersHead>
      <Sheet slim>
        <Section title="Users" bare>
          <p className="hint onpage">
            Every user sees all projects and works in them. An administrator also manages the
            users.
          </p>
          {making && (
            <NewUser
              made={() => {
                setStand((before) => before + 1);
              }}
              close={() => {
                setMaking(false);
              }}
            />
          )}
          {users.length === 0 ? (
            <None>{unknown ? OLDER : "The users are loading."}</None>
          ) : (
            <LongList
              soFar={soFar}
              shown={Math.min(soFar.most, users.length)}
              of={users.length}
            >
              <Rows label="Users">
                {users.slice(0, soFar.most).map((user) => (
                  <Row
                    key={user.id}
                    href={userAddress(user.id)}
                    title={user.id === own ? `${user.name}, you` : user.name}
                    about={isAdministrator(user) ? "Administrator" : undefined}
                    state={<StateOfUser user={user} />}
                    when={
                      user.last_sign_in === null ? (
                        "never signed in"
                      ) : (
                        <Time value={user.last_sign_in} />
                      )
                    }
                  />
                ))}
              </Rows>
            </LongList>
          )}
        </Section>
      </Sheet>
    </Page>
  );
}

export const OLDER =
  "The server is older than this page. The users stand here once it is as new.";

const STATES: Record<Account["state"], [Look, string]> = {
  active: ["ok", "active"],
  password_due: ["idle", "invited"],
  switched_off: ["idle", "switched off"],
};

export function StateOfUser({ user }: { user: Account }) {
  const [look, words] = STATES[user.state];
  return <Chip look={look}>{words}</Chip>;
}

interface NewUserProps {
  /** The user was made. The list is out of date. */
  made: () => void;
  close: () => void;
}

/** The form for a new user, and after it the password for them. */
function NewUser({ made, close }: NewUserProps) {
  const [name, setName] = useState("");
  const [administrator, setAdministrator] = useState(false);
  const [given, setGiven] = useState<OneTime | null>(null);
  const called = name.trim();
  if (given !== null) {
    return (
      <Card title={`${called} can sign in now`}>
        <OneTimePassword name={called} given={given} done={close} />
      </Card>
    );
  }
  return (
    <Card title="A new user">
      <ProofForm
        label="A new user"
        button="Make the user"
        cancel={close}
        send={async (proof) => {
          setGiven(await makeUser(called, administrator ? "administrator" : "user", proof));
          made();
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
          hint="They sign in with it, and the pages show it."
        />
        <Check
          label="An administrator"
          checked={administrator}
          change={setAdministrator}
          hint="An administrator makes, changes and removes users."
        />
      </ProofForm>
    </Card>
  );
}
