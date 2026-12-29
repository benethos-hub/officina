import { useCallback } from "react";

/** How far from its end a page still counts as at its end, in pixels. */
const NEAR = 60;

/**
 * Keep a page at its end while it grows, as in every talk.
 *
 * It begins there. A person who scrolls up stays where they are. The function that
 * this gives is the `ref` of the part that grows.
 */
export function useStayAtEnd(): (part: HTMLElement | null) => (() => void) | undefined {
  return useCallback((part) => {
    const page = part?.closest<HTMLElement>(".old");
    if (part === null || page === null || page === undefined) return undefined;
    let atEnd = true;
    let before = 0;

    function look() {
      if (!page) return;
      // The page can have grown since it was moved. Only a way up leaves the end.
      if (page.scrollTop < before) atEnd = false;
      if (page.scrollHeight - page.scrollTop - page.clientHeight < NEAR) atEnd = true;
      before = page.scrollTop;
    }

    const growth = new ResizeObserver(() => {
      if (!atEnd) return;
      page.scrollTop = page.scrollHeight;
      before = page.scrollTop;
    });
    growth.observe(part);
    page.addEventListener("scroll", look);
    return () => {
      growth.disconnect();
      page.removeEventListener("scroll", look);
    };
  }, []);
}
