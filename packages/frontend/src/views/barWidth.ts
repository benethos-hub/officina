// Whether the bar at the side is narrow. The browser keeps what a person chose.

import { useSyncExternalStore } from "react";

import { keep, useKept } from "./kept";

/** What a person chose in a window with room: `narrow`, or nothing for wide. */
const WITH_ROOM = "officina-bar";
/** What a person chose in a small window: `wide`, or nothing for narrow. */
const SMALL = "officina-bar-small";
/** Below this width the bar is narrow by itself. */
const IS_SMALL = "(width < 700px)";

function listen(changed: () => void) {
  if (typeof window.matchMedia !== "function") return () => undefined;
  const size = window.matchMedia(IS_SMALL);
  size.addEventListener("change", changed);
  return () => {
    size.removeEventListener("change", changed);
  };
}

function isSmall(): boolean {
  return typeof window.matchMedia === "function" && window.matchMedia(IS_SMALL).matches;
}

/**
 * Say whether the bar is narrow, and give the way to change it.
 *
 * A small window makes it narrow by itself. A person can still widen it there.
 * The choice for a small window and the one for a window with room are kept apart.
 */
export function useBarWidth(): [narrow: boolean, flip: () => void] {
  const small = useSyncExternalStore(listen, isSmall);
  const withRoom = useKept(WITH_ROOM);
  const inSmall = useKept(SMALL);
  const narrow = small ? inSmall !== "wide" : withRoom === "narrow";
  return [
    narrow,
    () => {
      if (small) keep(SMALL, narrow ? "wide" : null);
      else keep(WITH_ROOM, narrow ? null : "narrow");
    },
  ];
}
