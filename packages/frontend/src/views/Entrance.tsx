import type { ReactNode } from "react";

import { Button, Buttons } from "../blocks/Button";
import { Cover } from "../blocks/Cover";
import { ShownOnce } from "../blocks/ShownOnce";
import { StandalonePage } from "../blocks/StandalonePage";
import { useTabTitle } from "../blocks/tabTitle";
import { ICON, NAME } from "../brand";
import { UserContext, page, useEntry } from "../live/session";
import type { Entry } from "../live/session";
import { FirstPassword } from "./FirstPassword";
import { SecondStep } from "./SecondStep";
import { SignInForm } from "./SignInForm";

/**
 * The way into the interface. Nobody sees a page before they signed in. When a session ends,
 * the open page is hidden and stays as it is until the same user is back.
 */
export function Entrance({ children }: { children: ReactNode }) {
  const entry = useEntry();
  const { inside, asked, unreachable } = entry;
  if (inside !== null) {
    return (
      <UserContext value={inside.user}>
        {children}
        {asked !== null && <SessionEnded entry={entry} name={inside.user?.name} />}
      </UserContext>
    );
  }
  if (asked !== null) return <Step entry={entry} asked={asked} />;
  if (!unreachable) return null;
  return (
    <Outside title="The server cannot be reached" lead="This page tries again by itself.">
      {null}
    </Outside>
  );
}

interface StepProps {
  entry: Entry;
  asked: NonNullable<Entry["asked"]>;
}

/** What a person has to do before the first page opens. */
function Step({ entry, asked }: StepProps) {
  if (asked.at === "first_password") {
    return (
      <Outside title={OWN_PASSWORD} lead={`Hello ${asked.user.name}. ${WHY_OWN}`}>
        <FirstPassword done={entry.goOn} />
      </Outside>
    );
  }
  if (asked.at === "second_step") {
    return (
      <Outside title={SECOND_STEP} lead={WHY_SECOND}>
        <SecondStep ways={asked.ways} done={entry.goOn} />
      </Outside>
    );
  }
  if (!asked.users_exist) return <NoUser look={entry.look} />;
  return (
    <Outside title="Sign in" lead={asked.ended === undefined ? undefined : ENDED}>
      <SignInForm done={entry.goOn} />
      <p className="hint">
        Is the password gone? An administrator can give you a new one-time password.
      </p>
    </Outside>
  );
}

const SECOND_STEP = "One more step";
const WHY_SECOND = "The password is right. Now show your second factor.";
const ENDED = "The sign-in took too long, or a code was wrong too often. Begin with the password.";
const OWN_PASSWORD = "Set a password of your own";
const WHY_OWN = "The password that you were given holds for this one time.";

/** The first user is made at the server, since nobody could let them in here. */
function NoUser({ look }: { look: () => void }) {
  return (
    <Outside
      title="No user exists yet"
      lead="The first one is made on the machine of the server. Run this command there, with a name of your choice."
    >
      <ShownOnce what="the command">
        benethos-officina-server users create-admin NAME
      </ShownOnce>
      <p className="hint">
        It prints a password that holds for one sign-in and for seven days. After that you
        set one of your own.
      </p>
      <Buttons>
        <Button look="main" onClick={look}>
          I have made one
        </Button>
      </Buttons>
    </Outside>
  );
}

/** The sign-in above the page that is open. */
function SessionEnded({ entry, name }: { entry: Entry; name: string | undefined }) {
  if (entry.asked?.at === "first_password") {
    return (
      <Cover title={OWN_PASSWORD} lead={WHY_OWN}>
        <FirstPassword done={entry.goOn} />
      </Cover>
    );
  }
  if (entry.asked?.at === "second_step") {
    return (
      <Cover title={SECOND_STEP} lead={WHY_SECOND}>
        <SecondStep ways={entry.asked.ways} done={entry.goOn} />
      </Cover>
    );
  }
  return (
    <Cover
      title="Your session ended"
      lead={
        name === undefined
          ? "Sign in to go on."
          : `Sign in again as ${name}. The page stays as it is, with everything that you have not sent.`
      }
    >
      <SignInForm name={name} done={entry.goOn} />
      {name !== undefined && (
        <>
          <Buttons>
            <Button
              small
              onClick={() => {
                page.beginAnew();
              }}
            >
              Sign in as someone else
            </Button>
          </Buttons>
          <p className="hint">For someone else the page begins anew.</p>
        </>
      )}
    </Cover>
  );
}

interface OutsideProps {
  title: string;
  lead?: string;
  children: ReactNode;
}

/** A page for a person who is not signed in. It has no bar that keeps the title of the tab. */
function Outside({ title, lead, children }: OutsideProps) {
  useTabTitle(() => 0);
  return (
    <StandalonePage icon={ICON} name={NAME} title={title} lead={lead}>
      {children}
    </StandalonePage>
  );
}
