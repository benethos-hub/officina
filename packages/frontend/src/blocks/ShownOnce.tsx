import { useState } from "react";

import { Button } from "./Button";
import { useOwnFocus } from "./ownFocus";
import "./shownonce.css";

interface Props {
  /** What the value is, as "the password". A screen reader says it with the button. */
  what: string;
  /** The value itself. This block keeps it nowhere. */
  children: string;
}

/**
 * A value that a person takes along now, as a password that the server shows once. The
 * button copies it and says whether that worked. A person can lose the value else, so it
 * comes into sight and takes the focus. A form around it with a field keeps the focus there.
 */
export function ShownOnce({ what, children }: Props) {
  const [said, setSaid] = useState("");
  const part = useOwnFocus<HTMLDivElement>();

  async function copy() {
    setSaid("");
    setSaid((await isCopied(children)) ? "Copied." : BY_HAND);
  }

  return (
    <div ref={part} className="shownonce" role="group" aria-label={what} tabIndex={-1}>
      <div className="value">
        <code>{children}</code>
        <Button small icon="copy" aria-label={`Copy ${what}`} onClick={() => void copy()}>
          Copy
        </Button>
      </div>
      <p className="hint" role="status">
        {said}
      </p>
    </div>
  );
}

const BY_HAND = "The browser did not copy it. Mark it and copy it by hand.";

/** A page that is not served over a safe connection has no clipboard. */
async function isCopied(value: string): Promise<boolean> {
  const clipboard = navigator.clipboard as Clipboard | undefined;
  if (clipboard === undefined) return false;
  return clipboard.writeText(value).then(
    () => true,
    () => false,
  );
}
