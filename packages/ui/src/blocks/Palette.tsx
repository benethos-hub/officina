import type { KeyboardEvent, ReactNode } from "react";

import { Icon } from "./Icon";
import type { IconName } from "./Icon";
import { useOwnFocus } from "./ownFocus";
import "./card.css";
import "./field.css";
import "./palette.css";

interface PaletteProps {
  /** What the window is for, for a screen reader. */
  label: string;
  /** Called on Escape and on a click beside the window. */
  close: () => void;
  children: ReactNode;
}

/**
 * A small window above the page, for a search. Escape and a click beside it
 * close it. The arrow keys go through its field and its hits, and Enter in the
 * field opens the first hit. When it closes, the focus goes back to where it was.
 * Until then it stays in the window.
 */
export function Palette({ label, close, children }: PaletteProps) {
  const own = useOwnFocus<HTMLDivElement>();

  function onKey(pressed: KeyboardEvent<HTMLDivElement>) {
    const whole = pressed.currentTarget;
    const stops = [...whole.querySelectorAll<HTMLElement>("input, a")];
    const at = stops.findIndex((stop) => stop === document.activeElement);
    let next: HTMLElement | undefined;
    if (pressed.key === "Escape") {
      close();
    } else if (pressed.key === "Enter" && pressed.target instanceof HTMLInputElement) {
      whole.querySelector("a")?.click();
    } else if (pressed.key === "ArrowDown" || pressed.key === "ArrowUp") {
      next = stops[at + (pressed.key === "ArrowDown" ? 1 : -1)];
    } else if (pressed.key === "Tab") {
      // Behind the last stop comes the first one, not the page below the window.
      if (pressed.shiftKey && at <= 0) next = stops.at(-1);
      if (!pressed.shiftKey && at === stops.length - 1) next = stops[0];
    }
    if (next === undefined) return;
    pressed.preventDefault();
    next.focus();
  }

  return (
    <div
      className="veil"
      onMouseDown={(pressed) => {
        if (pressed.target === pressed.currentTarget) close();
      }}
    >
      <div
        ref={own}
        className="card palette"
        role="dialog"
        aria-modal="true"
        aria-label={label}
        // A click between the hits leaves the focus in the window.
        tabIndex={-1}
        onKeyDown={onKey}
      >
        {children}
      </div>
    </div>
  );
}

interface FieldProps {
  /** What it finds, for a screen reader. */
  label: string;
  /** The words in the empty field. */
  placeholder: string;
  words: string;
  change: (words: string) => void;
}

/** The field of the window. It has the focus when the window opens. */
export function PaletteField({ label, placeholder, words, change }: FieldProps) {
  return (
    <input
      type="search"
      className="field"
      aria-label={label}
      placeholder={placeholder}
      value={words}
      onChange={(changed) => {
        change(changed.target.value);
      }}
    />
  );
}

/** What was found. It scrolls when it is longer than the window. */
export function Hits({ children }: { children: ReactNode }) {
  return <div className="hits">{children}</div>;
}

interface GroupProps {
  title: string;
  /** A line below the hits, as that more of them fit. */
  below?: string | undefined;
  children: ReactNode;
}

/** The hits of one kind under their title. */
export function HitGroup({ title, below, children }: GroupProps) {
  return (
    <section aria-label={title}>
      <h3>{title}</h3>
      {children}
      {below !== undefined && <p className="hint">{below}</p>}
    </section>
  );
}

interface HitProps {
  href: string;
  icon: IconName;
  title: string;
  /** A line below the title. */
  about?: string | undefined;
  /** What stands at the right: where it belongs, how it stands. */
  beside?: ReactNode;
  /** Called when a person opens it. */
  pick: () => void;
}

/** One hit. All of it is the link. */
export function Hit({ href, icon, title, about, beside, pick }: HitProps) {
  return (
    <a className="hit" href={href} onClick={pick}>
      <Icon name={icon} />
      <span className="what">
        {title}
        {about !== undefined && <small>{about}</small>}
      </span>
      {beside}
    </a>
  );
}
