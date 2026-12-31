import { useState } from "react";

import { changePassword } from "../api/me";
import { Button } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { Password } from "../blocks/Form";
import { LONGEST, SHORTEST, sayLength } from "./passwordRule";
import { ProofForm } from "./ProofForm";
import { Time } from "./Time";

interface Props {
  /** When the password was set, or null when that is not known. */
  setAt: string | null;
  changed: () => void;
}

/** The own password, with a way to change it. */
export function OwnPassword({ setAt, changed }: Props) {
  const [step, setStep] = useState<"rest" | "changing" | "done">("rest");
  return (
    <Card
      title="Password"
      tools={
        step !== "changing" && (
          <Button
            small
            aria-label="Change the password"
            onClick={() => {
              setStep("changing");
            }}
          >
            Change
          </Button>
        )
      }
    >
      {step === "changing" ? (
        <NewPassword
          cancel={() => {
            setStep("rest");
          }}
          done={() => {
            setStep("done");
            changed();
          }}
        />
      ) : (
        <p role="status">
          {step === "done" && "The password was changed, and your other sessions ended. "}
          {setAt !== null && (
            <>
              Set <Time value={setAt} />.
            </>
          )}
        </p>
      )}
      <p className="hint">A new password ends your other sessions. It does not run out. Your tokens stay.</p>
    </Card>
  );
}

function NewPassword({ cancel, done }: { cancel: () => void; done: () => void }) {
  const [password, setPassword] = useState("");
  return (
    <ProofForm
      label="Change the password"
      button="Set the password"
      asksFirst="Your password now"
      cancel={cancel}
      send={async (proof) => {
        await changePassword(password, proof);
        done();
      }}
    >
      <Password
        label="New password"
        which="new"
        hint={sayLength(password)}
        value={password}
        change={setPassword}
        required
        minLength={SHORTEST}
        maxLength={LONGEST}
      />
    </ProofForm>
  );
}
