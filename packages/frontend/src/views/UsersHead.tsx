import type { ReactNode } from "react";

import { None, Page, Section, Sheet } from "../blocks/Page";
import { PageHead } from "../blocks/PageHead";
import { useUser } from "../live/session";
import { OVERVIEW, SIGN_INS, USERS } from "./address";

interface Props {
  open: "users" | "sign-ins";
  /** How many users there are. */
  count?: number | undefined;
  children?: ReactNode;
}

/** The head of the two pages about the users: the list and the record. */
export function UsersHead({ open, count, children }: Props) {
  return (
    <PageHead
      steps={[{ label: "Overview", address: OVERVIEW }, { label: "Users" }]}
      title="Users"
      tabs={[
        { label: "Users", address: USERS, icon: "users", count },
        { label: "Sign-ins", address: SIGN_INS, icon: "threads" },
      ]}
      open={open === "users" ? USERS : SIGN_INS}
      tabName={open === "users" ? "Users" : "Sign-ins"}
    >
      {children}
    </PageHead>
  );
}

/** Shows a page to an administrator alone. The server refuses its requests to others. */
export function ForAdministrators({ children }: { children: ReactNode }) {
  const user = useUser();
  if (user?.administrator === true) return children;
  return (
    <Page>
      <PageHead steps={[{ label: "Overview", address: OVERVIEW }]} title="Users" />
      <Sheet slim>
        <Section title="Users" bare>
          <None>
            {user === null
              ? "Nobody signs in at this server yet, so nobody can manage the users here."
              : "Only an administrator manages the users."}
          </None>
        </Section>
      </Sheet>
    </Page>
  );
}
