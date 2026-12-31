import { CHALLENGE_OF_SIGN_IN } from "../api/secondFactor";
import type { Way } from "../api/secondFactor";
import { showSecond, signOut } from "../api/session";
import type { Standing } from "../api/session";
import { Button, Buttons } from "../blocks/Button";
import { Form } from "../blocks/Form";
import { NextTry } from "./NextTry";
import { usePasswordTry } from "./passwordTry";
import { SecondPart } from "./SecondPart";
import { useSecondPart } from "./secondWays";

interface Props {
  /** The ways that the user has. */
  ways: Way[];
  /** Called with what the server said, when it took the second factor. */
  done: (standing: Standing) => void;
}

/** The second step of the sign-in, for a user with a second factor. */
export function SecondStep({ ways, done }: Props) {
  const part = useSecondPart(ways, CHALLENGE_OF_SIGN_IN);
  const { failed, refused, wait, busy, submit } = usePasswordTry();
  return (
    <Form
      label="Show the second factor"
      send={() => {
        submit(async () => {
          const second = await part.give();
          if (second !== undefined) done(await showSecond(second));
        });
      }}
    >
      {part.way === null && (
        <p>
          Your second factor is a passkey, and this browser cannot use it at this address. Open
          the page under the address where you added it.
        </p>
      )}
      <SecondPart part={part} refused={refused} />
      {failed !== null && !part.switched && <p role="alert">{failed}</p>}
      <NextTry wait={wait} />
      <Buttons>
        {part.way !== null && (
          <Button look="main" type="submit" disabled={busy}>
            {part.way === "passkey" ? "Ask the device" : "Sign in"}
          </Button>
        )}
        <Button
          onClick={() => {
            submit(async () => {
              await signOut();
              done({ at: "out", users_exist: true });
            });
          }}
        >
          Begin again
        </Button>
      </Buttons>
    </Form>
  );
}
