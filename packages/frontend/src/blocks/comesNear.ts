import { useEffect, useRef, useState } from "react";
import type { RefObject } from "react";

/** How far outside of what a person sees a part counts as near. */
const NEAR = "300px";

/**
 * Say whether a part has come near to what a person sees, so that what is far away need
 * not be loaded. Once it was near, that stays. What this gives is the `ref` of the part.
 */
export function useComesNear<Part extends Element>(): [RefObject<Part | null>, boolean] {
  const part = useRef<Part>(null);
  const [near, setNear] = useState(false);
  useEffect(() => {
    const { current } = part;
    if (near || current === null) return undefined;
    const sight = new IntersectionObserver(
      (seen) => {
        if (seen.some(({ isIntersecting }) => isIntersecting)) setNear(true);
      },
      { rootMargin: NEAR },
    );
    sight.observe(current);
    return () => {
      sight.disconnect();
    };
  }, [near]);
  return [part, near];
}
