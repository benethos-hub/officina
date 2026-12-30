import { useCallback } from "react";

/** How far from its end a history still counts as at its end, in pixels. */
const NEAR = 60;

/**
 * Keep a history at its end while it grows or gets less room, as in every talk.
 *
 * It begins there. A person who scrolls up stays where they are. The function that
 * this gives is the `ref` of the part that grows. The element around it scrolls.
 */
export function useStayAtEnd(): (part: HTMLElement | null) => (() => void) | undefined {
  return useCallback((part) => {
    const around = part?.parentElement;
    if (part === null || around === null || around === undefined) return undefined;
    let atEnd = true;
    let before = 0;

    function look() {
      if (!around) return;
      // It can have grown since it was moved. Only a way up leaves the end.
      if (around.scrollTop < before) atEnd = false;
      if (around.scrollHeight - around.scrollTop - around.clientHeight < NEAR) atEnd = true;
      before = around.scrollTop;
    }

    const growth = new ResizeObserver(() => {
      if (!atEnd) return;
      around.scrollTop = around.scrollHeight;
      before = around.scrollTop;
    });
    growth.observe(part);
    // It gets less room when the field below it grows or a question comes in.
    growth.observe(around);
    around.addEventListener("scroll", look);
    return () => {
      growth.disconnect();
      around.removeEventListener("scroll", look);
    };
  }, []);
}
