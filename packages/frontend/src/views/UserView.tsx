import { useState } from "react";

import type { Account } from "../api/users";
import { Loading } from "../blocks/Loading";
import { None, Page, Section, Sheet } from "../blocks/Page";
import { PageHead } from "../blocks/PageHead";
import { useUser } from "../live/session";
import { useAccounts } from "../live/users";
import { OVERVIEW, USERS } from "./address";
import { SignIns } from "./SignIns";
import { AccessOfUser } from "./AccessOfUser";
import { EndOfUser } from "./EndOfUser";
import { NameOfUser } from "./NameOfUser";
import { RoleOfUser } from "./RoleOfUser";
import { ForAdministrators } from "./UsersHead";
import { StateOfUser } from "./UsersView";

/** What each card of the page is given. */
export interface OfUser {
  user: Account;
  /** It is the user who is signed in. */
  own: boolean;
  /** Something about the user was changed. The page loads it again. */
  changed: () => void;
}

/** The page of one user, for an administrator. */
export function UserView({ id }: { id: string }) {
  return (
    <ForAdministrators>
      <OneUser id={id} />
    </ForAdministrators>
  );
}

function OneUser({ id }: { id: string }) {
  const [stand, setStand] = useState(0);
  const { data, unknown } = useAccounts(stand);
  const own = useUser().id === id;
  const user = data?.users.find((one) => one.id === id);
  const steps = [
    { label: "Overview", address: OVERVIEW },
    { label: "Users", address: USERS },
  ];
  if (user === undefined) {
    if (data === null) return <Loading unknown={unknown} />;
    return (
      <Page>
        <PageHead steps={steps} title="No such user" />
        <Sheet slim>
          <Section title="No such user" bare>
            <None>There is no user at this address. They can be removed.</None>
          </Section>
        </Sheet>
      </Page>
    );
  }
  const given: OfUser = {
    user,
    own,
    changed: () => {
      setStand((before) => before + 1);
    },
  };
  return (
    <Page>
      <PageHead
        steps={[...steps, { label: user.name }]}
        title={user.name}
        lead={own ? "This is you." : undefined}
      >
        <StateOfUser user={user} />
      </PageHead>
      <Sheet slim>
        <Section title={user.name} bare>
          <NameOfUser {...given} />
          <RoleOfUser {...given} />
          <AccessOfUser {...given} />
          {!own && <EndOfUser {...given} />}
        </Section>
        <Section title="What happened">
          <SignIns of={{ id }} stand={stand} />
        </Section>
      </Sheet>
    </Page>
  );
}
