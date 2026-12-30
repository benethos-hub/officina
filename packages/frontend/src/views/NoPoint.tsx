import { useEffect, useRef } from "react";

/**
 * Stands where a point would that a link leads to. The address can name one that a clearing
 * of the archive removed.
 */
export function NoPoint({ number }: { number: number }) {
  const part = useRef<HTMLElement>(null);
  useEffect(() => {
    // A link to a point takes the focus there and brings it into sight. So does this one.
    part.current?.focus({ preventScroll: true });
    part.current?.scrollIntoView({ block: "nearest" });
  }, []);
  const name = `Point ${String(number)}`;
  return (
    <section ref={part} aria-label={name} tabIndex={-1}>
      <h2>{name}</h2>
      <p className="hint">It is not here. A clearing of the archive removes points for good.</p>
    </section>
  );
}
