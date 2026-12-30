import { useState } from "react";
import type { ReactNode } from "react";

import { Button } from "./Button";
import { Dialog } from "./Dialog";
import { Caption } from "./Exhibit";
import "./openexhibit.css";

interface Props {
  name: string;
  /** A line about it, as its kind and its size. */
  about: ReactNode;
  sign: ReactNode;
  /** What can be done with it. The button that closes the window comes behind that. */
  tools: ReactNode;
  /** A line that stays in sight, as that this is a part of it. */
  hint?: string | undefined;
  /** It takes all the room there is. A text takes as much as it needs. */
  fills: boolean;
  close: () => void;
  children: ReactNode;
}

/** One thing that was made, in a window above the page and as large as that allows. */
export function OpenExhibit(props: Props) {
  const { name, about, sign, tools, hint, fills, close, children } = props;
  return (
    <Dialog
      label={`Preview of ${name}`}
      look={fills ? "openexhibit fills" : "openexhibit"}
      close={close}
    >
      <header>
        <Caption
          name={name}
          about={about}
          sign={sign}
          tools={
            <>
              {tools}
              <Button small onClick={close}>
                Close
              </Button>
            </>
          }
        />
        {hint !== undefined && <p className="hint">{hint}</p>}
      </header>
      {children}
    </Dialog>
  );
}

interface PictureProps {
  address: string;
  /** What it shows, for a screen reader. */
  words: string;
  /** It is made of lines and has no size of its own. */
  scales: boolean;
  /** What stands there when the picture cannot be shown. */
  instead: ReactNode;
}

/** A whole picture, no larger than it is, on a light ground. */
export function LargePicture({ address, words, scales, instead }: PictureProps) {
  const [broken, setBroken] = useState(false);
  if (broken) return <>{instead}</>;
  return (
    <div className="largepicture">
      <img
        className={scales ? "scales" : undefined}
        src={address}
        alt={words}
        onError={() => {
          setBroken(true);
        }}
      />
    </div>
  );
}

/** A text to read. */
export function LargeText({ children }: { children: ReactNode }) {
  return <div className="largetext">{children}</div>;
}

/** What the browser shows with a viewer of its own. */
export function LargePages({ address, title }: { address: string; title: string }) {
  return <iframe className="largepages" src={address} title={title} />;
}

/** The sign of a thing that cannot be shown, with the reason. */
export function NotShown({ sign, children }: { sign: ReactNode; children: ReactNode }) {
  return (
    <div className="notshown">
      {sign}
      <p>{children}</p>
    </div>
  );
}
