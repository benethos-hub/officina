import { useEffect, useRef, useState } from "react";
import type { RefObject } from "react";

const FIELDS = "input, select, textarea";
const SENDS = "button[type=submit]";

/**
 * Take the focus into a part that a person opened, and give it back when the part is
 * gone. The first field of the part takes it. Without a field the button that sends it does,
 * and else the part itself. The part comes into sight as a whole, with the buttons at its end.
 *
 * What this gives is the `ref` of the part. A part without a field needs a `tabIndex`
 * of -1. With `opened` as false nothing happens, for a part that is always there.
 */
export function useOwnFocus<Part extends HTMLElement>(
  opened = true,
): RefObject<Part | null> {
  const part = useRef<Part>(null);
  const [before] = useState(() => document.activeElement);
  useEffect(() => {
    const { current } = part;
    if (!opened || current === null) return undefined;
    const around = current.closest("li, section");
    const first = current.querySelector<HTMLElement>(FIELDS) ?? current.querySelector<HTMLElement>(SENDS);
    (first ?? current).focus({ preventScroll: true });
    current.scrollIntoView({ block: "nearest" });
    return () => {
      // In development React also runs this for a part that stays.
      if (current.isConnected) return;
      // Whoever went on elsewhere keeps the focus there.
      if (document.activeElement !== document.body) return;
      openerIn(around, before)?.focus();
    };
  }, [before, opened]);
  return part;
}

/** Find what had the focus. A button that the part replaced stands there anew. */
function openerIn(around: Element | null, before: Element | null) {
  if (before === null) return undefined;
  if (before instanceof HTMLElement && before.isConnected) return before;
  const buttons = [...(around?.querySelectorAll("button") ?? [])];
  return buttons.find((button) => nameOf(button) === nameOf(before));
}

function nameOf(part: Element): string {
  return part.getAttribute("aria-label") ?? part.textContent;
}
