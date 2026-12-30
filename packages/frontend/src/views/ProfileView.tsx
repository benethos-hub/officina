import { useState } from "react";

import { Card } from "../blocks/Card";
import { None, Page, Section, Sheet } from "../blocks/Page";
import { PageHead } from "../blocks/PageHead";
import { useMe } from "../live/me";
import { useUser } from "../live/session";
import { OVERVIEW } from "./address";
import { OwnPassword } from "./OwnPassword";
import { OwnSecondFactor } from "./OwnSecondFactor";
import { OwnSessions } from "./OwnSessions";
import { OwnText } from "./OwnText";
import { OwnTokens } from "./OwnTokens";
import { SignIns } from "./SignIns";

/** The page of the user who is signed in. */
export function ProfileView() {
  const user = useUser();
  return (
    <Page>
      <PageHead
        steps={[{ label: "Overview", address: OVERVIEW }, { label: "Your profile" }]}
        title="Your profile"
      />
      <Sheet slim>
        {user === null ? (
          <Section title="Your profile" bare>
            <None>Nobody signs in at this server yet, so there is no profile.</None>
          </Section>
        ) : (
          <Profile name={user.name} administrator={user.administrator} />
        )}
      </Sheet>
    </Page>
  );
}

function Profile({ name, administrator }: { name: string; administrator: boolean }) {
  const [stand, setStand] = useState(0);
  const changed = () => {
    setStand((before) => before + 1);
  };
  const { data: me } = useMe(stand);
  return (
    <>
      <Section title="Your profile" bare>
        <Card title="Name">
          <p>{name}</p>
          <p className="hint">
            You sign in with it, and others see it at what you did. No model is told the name.{" "}
            {administrator
              ? "You are an administrator and change it on the page of the users."
              : "An administrator can change it."}
          </p>
        </Card>
        {me?.text !== undefined && <OwnText text={me.text} changed={changed} />}
        <OwnPassword setAt={me?.password_set_at ?? null} changed={changed} />
        <OwnSecondFactor stand={stand} changed={changed} />
        <OwnSessions stand={stand} changed={changed} />
        <OwnTokens stand={stand} changed={changed} />
      </Section>
      <Section title="What happened">
        <SignIns of="own" stand={stand} />
      </Section>
    </>
  );
}
