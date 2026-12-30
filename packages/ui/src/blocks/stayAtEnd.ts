import { useCallback } from "react";

/** How far from its end a history still counts as at its end, in pixels. */
const NEAR = 60;
/** What stays free above something that a person opened, in pixels. */
const ABOVE = 12;

/**
 * Keep a history at its end while it grows or gets less room, as in every talk.
 *
 * It begins there. A person who scrolls away stays where they are. What a person opens
 * is read from its beginning, so that stays in sight. The function that this gives is the
 * `ref` of the part that grows. The element around it scrolls, and in a narrow window the
 * whole page does.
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
  /** What a person opened or closed last, and how high it was. */
  let clicked: { fold: Element; height: number } | null = null;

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
    if (!atEnd && Math.abs(left) < NEAR) {
      atEnd = true;
      // Whoever comes back to the end is done with what they opened.
      clicked = null;
    }
    before = scroller.scrollTop;
  }

  /** The click comes first. What it opens grows after it. */
  function click({ target }: Event) {
    const fold = target instanceof Element ? target.closest("summary")?.parentElement : null;
    if (fold) clicked = { fold, height: fold.getBoundingClientRect().height };
  }

  /** What grew because a person opened it, or null when something else changed. */
  function opened(): Element | null {
    if (clicked === null) return null;
    const { fold, height } = clicked;
    clicked.height = fold.getBoundingClientRect().height;
    return clicked.height > height ? fold : null;
  }

  function grew() {
    const { scroller } = place();
    const fold = opened();
    // To hold what stands below it, the browser can have moved it out of sight.
    if (fold !== null) scroller.scrollTop = before;
    if (atEnd) {
      const { left } = place();
      const above = fold === null ? left : topOf(fold) - topOf(scroller) - ABOVE;
      const way = Math.min(left, Math.max(above, 0));
      scroller.scrollTop += way;
      atEnd = left - way < NEAR;
    }
    before = scroller.scrollTop;
  }

  const growth = new ResizeObserver(grew);
  // It gets less room when the field below it grows, a question comes in or the window
  // gets lower.
  for (const one of new Set([part, history, talk, page])) growth.observe(one);
  history.addEventListener("scroll", look);
  page.addEventListener("scroll", look);
  history.addEventListener("click", click);
  return () => {
    growth.disconnect();
    history.removeEventListener("scroll", look);
    page.removeEventListener("scroll", look);
    history.removeEventListener("click", click);
  };
}

function topOf(part: Element): number {
  return part.getBoundingClientRect().top;
}
