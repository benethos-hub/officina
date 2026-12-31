import type { Way } from "../api/secondFactor";
import { Button, Buttons } from "../blocks/Button";
import { Input } from "../blocks/Form";
import type { SecondPartState } from "./secondWays";

/** The words of the button that leads to each way. */
const TAKE: Record<Way, string> = {
  passkey: "Use a passkey",
  code: "Use a code from an app",
  recovery_code: "Use a recovery code",
};

/** A right code is refused too when it was used before, as in the sign-in just now. */
const ONCE =
  "A code works once. If you used this one already, such as for the sign-in, wait for the next one. That can take a minute.";

interface Props {
  part: SecondPartState;
  /** The server took the last try for wrong. */
  refused: boolean;
}

/** The fields for the second factor, and the buttons to the other ways. */
export function SecondPart({ part, refused }: Props) {
  const { ways, way, take, taken, code, setCode, switched } = part;
  if (way === null) return null;
  return (
    <>
      {way === "passkey" && (
        <p className="hint">Your device asks for a PIN, a finger or a face.</p>
      )}
      {way === "code" && (
        <Input
          label="Code from your app"
          hint={refused && !switched ? ONCE : undefined}
          autoFocus={taken}
          value={code}
          change={setCode}
          short
          required
          inputMode="numeric"
          autoComplete="one-time-code"
          pattern="\s*(\d\s*){6}"
          title="Six digits."
          maxLength={10}
        />
      )}
      {way === "recovery_code" && (
        <Input
          label="Recovery code"
          autoFocus={taken}
          value={code}
          change={setCode}
          required
          hint="It counts once in place of the second factor."
          autoComplete="off"
          autoCapitalize="none"
          spellCheck={false}
          maxLength={40}
        />
      )}
      {ways.length > 1 && (
        <Buttons>
          {ways
            .filter((other) => other !== way)
            .map((other) => (
              <Button
                key={other}
                small
                onClick={() => {
                  take(other);
                }}
              >
                {TAKE[other]}
              </Button>
            ))}
        </Buttons>
      )}
    </>
  );
}
