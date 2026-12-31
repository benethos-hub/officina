import { useState } from "react";
import type { ReactNode } from "react";

import { endAll, giveOneTimePassword, takeSecondFactors } from "../api/users";
import type { Account, OneTime } from "../api/users";
import { Button } from "../blocks/Button";
import { Card, Fact, Facts } from "../blocks/Card";
import { OneTimePassword } from "./OneTimePassword";
import { ProofForm } from "./ProofForm";
import { Removing } from "./Removing";
import { Time } from "./Time";
import type { OfUser } from "./UserView";
import "./users.css";

type Part = "password" | "factors" | "sessions" | "tokens";

/** How a user gets in: the password, the second factors, the sessions and the tokens. */
export function AccessOfUser({ user, own, changed }: OfUser) {
  const [open, setOpen] = useState<Part | null>(null);
  const [given, setGiven] = useState<OneTime | null>(null);
  const close = () => {
    setOpen(null);
  };
  // What is open goes with its last step, and the page shows how it stands now.
  const after = (request: Promise<void>) =>
    request.then(() => {
      close();
      changed();
    });
  const canChange = !own && open === null && given === null;
  const off = user.state === "switched_off";
  const way = (part: Part, words: string, what: string) => (
    <Button
      small
      aria-label={what}
      onClick={() => {
        setOpen(part);
      }}
    >
      {words}
    </Button>
  );
  return (
    <Card title="Access">
      <Facts stacks>
        <Line name="Password" way={canChange && !off && way("password", "Give a new one", GIVE)}>
          <PasswordOf user={user} />
        </Line>
        <Line
          name="Second factor"
          way={canChange && user.second_factors.length > 0 && way("factors", "Take away", TAKE)}
        >
          {sayNames(user.second_factors)}
        </Line>
        <Line
          name="Sessions"
          way={canChange && user.sessions > 0 && way("sessions", "End", END_SESSIONS)}
        >
          {user.sessions === 0 ? "none" : `${String(user.sessions)} open`}
        </Line>
        <Line
          name="Tokens"
          way={canChange && user.tokens.length > 0 && way("tokens", "Remove", END_TOKENS)}
        >
          {sayNames(user.tokens)}
        </Line>
      </Facts>
      {open === "password" && (
        <ProofForm
          label={GIVE}
          button="Make the password"
          cancel={close}
          send={async (proof) => {
            setGiven(await giveOneTimePassword(user.id, proof));
            close();
            changed();
          }}
        >
          <p>
            {user.name} gets a one-time password. The one that they have holds no longer, and
            their sessions and tokens end. The second factor stays.
          </p>
        </ProofForm>
      )}
      {given !== null && (
        <OneTimePassword
          name={user.name}
          given={given}
          done={() => {
            setGiven(null);
          }}
        />
      )}
      {open === "factors" && (
        <ProofForm
          label={TAKE}
          button="Take it away"
          risk
          cancel={close}
          send={(proof) => after(takeSecondFactors(user.id, proof))}
        >
          <p>
            The password alone lets {user.name} in then, and their sessions and tokens end. Do
            this when every device and every recovery code is lost.
          </p>
          <p>
            The password stays as it is. When somebody else may know it, give {user.name} a new
            one-time password as well.
          </p>
        </ProofForm>
      )}
      {open === "sessions" && (
        <Removing
          question={`End all sessions of ${user.name}? They sign in again to go on.`}
          button="End the sessions"
          stay="Cancel"
          remove={() => after(endAll(user.id, "sessions"))}
          keep={close}
        />
      )}
      {open === "tokens" && (
        <Removing
          question={`Remove all tokens of ${user.name}? Programs that use one no longer get in.`}
          button="Remove the tokens"
          stay="Cancel"
          remove={() => after(endAll(user.id, "tokens"))}
          keep={close}
        />
      )}
      {own && <p className="hint">You change your own access on the page of your profile.</p>}
    </Card>
  );
}

const GIVE = "Give a new one-time password";
const TAKE = "Take the second factor away";
const END_SESSIONS = "End all sessions";
const END_TOKENS = "Remove all tokens";

function sayNames(names: string[]): string {
  return names.length === 0 ? "none" : names.join(", ");
}

function PasswordOf({ user }: { user: Account }) {
  if (user.one_time_until !== null) {
    return (
      <>
        a one-time password, until <Time value={user.one_time_until} />
      </>
    );
  }
  if (user.password_set_at === null) return "none";
  return (
    <>
      their own, set <Time value={user.password_set_at} />
    </>
  );
}

/** A fact with the button that changes it at the end of its line. */
function Line({ name, way, children }: { name: string; way: ReactNode; children: ReactNode }) {
  return (
    <Fact name={name}>
      <span className="factline">
        <span>{children}</span>
        {way}
      </span>
    </Fact>
  );
}
