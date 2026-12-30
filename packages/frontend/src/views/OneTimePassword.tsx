import type { OneTime } from "../api/users";
import { Button, Buttons } from "../blocks/Button";
import { ShownOnce } from "../blocks/ShownOnce";
import { Time } from "./Time";

interface Props {
  /** The user it is for. */
  name: string;
  given: OneTime;
  /** Put it away. Nobody can read it after that. */
  done: () => void;
}

/** A one-time password for another user, with what to do with it. */
export function OneTimePassword({ name, given, done }: Props) {
  return (
    <>
      <p>
        Give this password to {name}. It is shown this one time. It holds for one sign-in, until{" "}
        <Time value={given.until} />.
      </p>
      <ShownOnce what="the password">{given.password}</ShownOnce>
      <Buttons>
        <Button look="main" onClick={done}>
          I have it
        </Button>
      </Buttons>
    </>
  );
}
