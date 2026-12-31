import { Button, Buttons } from "../blocks/Button";
import { ShownOnce } from "../blocks/ShownOnce";

/** Recovery codes, with what they are for. Nobody can read them after `done`. */
export function RecoveryCodes({ codes, done }: { codes: string[]; done: () => void }) {
  return (
    <>
      <p>
        These are your recovery codes. They are shown this one time. Each counts once in place
        of the second factor, for the day when you have no device at hand. Keep them where you
        find them without one.
      </p>
      <ShownOnce what="the recovery codes">{codes.join("\n")}</ShownOnce>
      <Buttons>
        <Button look="main" onClick={done}>
          I have them
        </Button>
      </Buttons>
    </>
  );
}
