import { useEffect, useRef } from "react";
import type { RefObject } from "react";

/**
 * Bring a part of a page into sight to which a link led, and give it the focus. What this
 * gives is the `ref` of the part, which needs a `tabIndex` of -1 then.
 */
export function useLed<Part extends HTMLElement>(led: boolean): RefObject<Part | null> {
  const part = useRef<Part>(null);
  useEffect(() => {
    if (!led) return;
    part.current?.focus({ preventScroll: true });
    part.current?.scrollIntoView({ block: "start" });
  }, [led]);
  return part;
}
