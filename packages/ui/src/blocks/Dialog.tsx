import type { KeyboardEvent, ReactNode } from "react";
import { createPortal } from "react-dom";

import { useOwnFocus } from "./ownFocus";
import "./card.css";
import "./dialog.css";

interface Props {
  /** What the window is for, for a screen reader. */
  label: string;
  /** The class that gives the window its size and its place. */
  look: string;
  /** Called on Escape and on a click beside the window. */
  close: () => void;
  /** Called with every other key. */
  onKey?: (pressed: KeyboardEvent<HTMLDivElement>) => void;
  children: ReactNode;
}

/** What the Tab key reaches in a window. */
const STOPS = "a[href], button:enabled, input, iframe";

/**
 * A window above the page. Escape and a click beside it close it. The focus goes into the
 * window and stays there, also behind the last stop and before the first one. When the
 * window closes, the focus goes back to where it was.
 */
export function Dialog({ label, look, close, onKey, children }: Props) {
  const own = useOwnFocus<HTMLDivElement>();

  function reach(end: "first" | "last") {
    const stops = own.current?.querySelectorAll<HTMLElement>(STOPS) ?? [];
    [...stops].at(end === "first" ? 0 : -1)?.focus();
  }

  // Around the place in the page something can cut it off, so it stands at the end of all.
  return createPortal(
    <div
      className="veil"
      onMouseDown={(pressed) => {
        if (pressed.target === pressed.currentTarget) close();
      }}
    >
      <Edge
        reached={() => {
          reach("last");
        }}
      />
      <div
        ref={own}
        className={`card dialog ${look}`}
        role="dialog"
        aria-modal="true"
        aria-label={label}
        // A click between the stops leaves the focus in the window.
        tabIndex={-1}
        onKeyDown={(pressed) => {
          if (pressed.key === "Escape") close();
          else onKey?.(pressed);
        }}
      >
        {children}
      </div>
      <Edge
        reached={() => {
          reach("first");
        }}
      />
    </div>,
    document.body,
  );
}

/**
 * A stop on each side of the window that nobody sees. The Tab key comes here when it would
 * leave the window, also out of a page that stands in it and takes the keys for itself.
 */
function Edge({ reached }: { reached: () => void }) {
  return <span className="edge" tabIndex={0} aria-hidden="true" onFocus={reached} />;
}
