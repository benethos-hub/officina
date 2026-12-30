import type { KeyboardEvent, ReactNode } from "react";

import { Dialog } from "./Dialog";
import { Icon } from "./Icon";
import type { IconName } from "./Icon";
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
 * A small window above the page, for a search. The arrow keys go through its field and
 * its hits, and Enter in the field opens the first hit.
 */
export function Palette({ label, close, children }: PaletteProps) {
  function onKey(pressed: KeyboardEvent<HTMLDivElement>) {
    const whole = pressed.currentTarget;
    if (pressed.key === "Enter" && pressed.target instanceof HTMLInputElement) {
      whole.querySelector("a")?.click();
    }
    if (pressed.key !== "ArrowDown" && pressed.key !== "ArrowUp") return;
    const stops = [...whole.querySelectorAll<HTMLElement>("input, a")];
    const at = stops.findIndex((stop) => stop === document.activeElement);
    const next = stops[at + (pressed.key === "ArrowDown" ? 1 : -1)];
    if (next === undefined) return;
    pressed.preventDefault();
    next.focus();
  }

  return (
    <Dialog label={label} look="palette" close={close} onKey={onKey}>
      {children}
    </Dialog>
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
