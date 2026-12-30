import { useCallback } from "react";

/** How far from its end a history still counts as at its end, in pixels. */
const NEAR = 60;

/**
 * Keep a history at its end while it grows or gets less room, as in every talk.
 *
 * It begins there. A person who scrolls away stays where they are. The function that
 * this gives is the `ref` of the part that grows. The element around it scrolls, and
 * in a narrow window the whole page does.
 */
export function useStayAtEnd(): (part: HTMLElement | null) => (() => void) | undefined {
  return useCallback((part) => {
    const history = part?.parentElement;
    if (part === null || history === null || history === undefined) return undefined;
    return stayAtEnd(part, history);
  }, []);
}

function stayAtEnd(part: HTMLElement, history: HTMLElement): () => void {
  const talk = history.closest<HTMLElement>(".talk") ?? history;
  const page = history.closest<HTMLElement>(".columns") ?? history;
  let atEnd = true;
  let before = 0;

  /** What scrolls now, and how far it is from the end. Past the end it is less than 0. */
  function place() {
    if (page !== history && getComputedStyle(page).overflowY === "auto") {
      // The end is the field. What stands beside a history comes below it here.
      const end = talk.getBoundingClientRect().bottom;
      const left = end - page.getBoundingClientRect().bottom;
      return { scroller: page, left: Math.max(left, -page.scrollTop) };
    }
    const { scrollHeight, scrollTop, clientHeight } = history;
    return { scroller: history, left: scrollHeight - scrollTop - clientHeight };
  }

  function look() {
    const { scroller, left } = place();
    // It can have grown since it was moved. Only a way up or past the end leaves it.
    if (scroller.scrollTop < before || left < -NEAR) atEnd = false;
    if (Math.abs(left) < NEAR) atEnd = true;
    before = scroller.scrollTop;
  }

  const growth = new ResizeObserver(() => {
    if (!atEnd) return;
    const { scroller, left } = place();
    scroller.scrollTop += left;
    before = scroller.scrollTop;
  });
  // It gets less room when the field below it grows, a question comes in or the window
  // gets lower.
  for (const one of new Set([part, history, talk, page])) growth.observe(one);
  history.addEventListener("scroll", look);
  page.addEventListener("scroll", look);
  return () => {
    growth.disconnect();
    history.removeEventListener("scroll", look);
    page.removeEventListener("scroll", look);
  };
}
