import { useEffect, useRef, useState } from "react";
import type { RefObject } from "react";

const FIELDS = "input, select, textarea";

/**
 * Take the focus into a part that a person opened, and give it back when the part is
 * gone. The first field of the part takes it, or the part itself when it has none.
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
    (current.querySelector<HTMLElement>(FIELDS) ?? current).focus();
    return () => {
      // While someone works at the code, React also runs this for a part that stays.
      if (current.isConnected) return;
      // Whoever went on elsewhere keeps the focus there.
      if (document.activeElement !== document.body) return;
      if (before instanceof HTMLElement) before.focus();
    };
  }, [before, opened]);
  return part;
}
