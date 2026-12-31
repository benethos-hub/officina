import { useLayoutEffect, useRef, useState } from "react";
import type { ReactNode } from "react";

import { Button } from "./Button";
import "./longlist.css";

/** How many rows a list shows at first, and how many each step adds. */
const STEP = 20;

/** How much of a long list a person asked for. */
export interface SoFar {
  /** How many rows a page shows, or asks the server for. */
  most: number;
  /** Ask for the rows behind those that stand there. */
  further: (shown: number) => void;
}

interface Asked {
  /** What narrows the list. Another filter begins anew. */
  filter?: string;
  /** How many rows there are, for a page that has all of them itself. Null until it has. */
  all?: number | null;
}

/**
 * Keep how much of a long list a person asked for. It stays when something new comes in.
 * A page that has the whole list shows as many more then, so that no row goes away.
 */
export function useSoFar({ filter = "", all = null }: Asked = {}): SoFar {
  const [asked, setAsked] = useState({ filter, most: STEP, of: all });
  let now = asked;
  if (asked.filter !== filter) now = { filter, most: STEP, of: all };
  else if (asked.of !== all) now = { filter, most: asked.most + added(asked.of, all), of: all };
  if (now !== asked) setAsked(now);
  return {
    most: now.most,
    further: (shown) => {
      setAsked({ filter, most: shown + STEP, of: all });
    },
  };
}

/** How many rows came in. Those that a page began with are no new ones. */
function added(before: number | null, now: number | null): number {
  return before === null || now === null ? 0 : Math.max(0, now - before);
}

interface Props {
  soFar: SoFar;
  /** How many rows stand there. */
  shown: number;
  /** How many there are in all. */
  of: number;
  /** The newest stand at the end, as in a talk. The older ones come in above them. */
  upwards?: boolean;
  /** The list with its rows. */
  children: ReactNode;
}

/**
 * A list that can get long. It comes in parts of 20. At its end it says how much of it
 * stands there, and a button brings the next part.
 */
export function LongList({ soFar, shown, of, upwards = false, children }: Props) {
  const { way, goOn } = useWayOn(shown, upwards);
  const rest = shown < of && (
    <p ref={way} className="sofar">
      {shown.toLocaleString()} of {of.toLocaleString()}
      <Button
        small
        onClick={() => {
          goOn();
          soFar.further(shown);
        }}
      >
        Show more
      </Button>
    </p>
  );
  return (
    <>
      {upwards && rest}
      {children}
      {!upwards && rest}
    </>
  );
}

/** The row beside which the new ones come in, and how far down it stood before. */
interface Awaited {
  row: Element;
  top: number;
}

/**
 * Whoever asks for more goes on with the new row beside those that stood there: the first one
 * below a list, the last one above a talk. The button is far from it then, or gone. In a talk
 * what a person reads stays where it is. `way` is the `ref` of the line with the button.
 */
function useWayOn(shown: number, upwards: boolean) {
  const way = useRef<HTMLParagraphElement>(null);
  const awaited = useRef<Awaited | null>(null);
  // Before the browser draws the new rows, so that nothing jumps.
  useLayoutEffect(() => {
    if (awaited.current === null) return;
    const { row, top } = awaited.current;
    const next = upwards ? row.previousElementSibling : row.nextElementSibling;
    if (next === null || next === way.current) return;
    awaited.current = null;
    if (upwards) keepPlace(row, top);
    // Meanwhile a person can have gone to another field.
    const at = document.activeElement;
    if (at !== document.body && !(way.current?.contains(at) ?? false)) return;
    firstToUse(next)?.focus({ preventScroll: true });
  }, [shown, upwards]);
  return {
    way,
    goOn: () => {
      const line = way.current;
      const row = upwards
        ? line?.nextElementSibling
        : line?.previousElementSibling?.lastElementChild;
      if (row) awaited.current = { row, top: row.getBoundingClientRect().top };
    },
  };
}

/** What a person can use in a row first. A tile is a link as a whole. */
function firstToUse(row: Element): HTMLElement | null {
  const within = "a, button, summary";
  return row.matches(within) ? (row as HTMLElement) : row.querySelector<HTMLElement>(within);
}

/** Scroll until a row stands where it did, whatever came in above it. */
function keepPlace(row: Element, top: number) {
  let part = row.parentElement;
  while (part !== null && !scrolls(part)) part = part.parentElement;
  if (part !== null) part.scrollTop += row.getBoundingClientRect().top - top;
}

/** In a narrow window a talk has its full height, and the page around it scrolls. */
function scrolls(part: Element): boolean {
  const { overflowY } = getComputedStyle(part);
  const holdsMore = part.scrollHeight > part.clientHeight;
  return holdsMore && (overflowY === "auto" || overflowY === "scroll");
}
