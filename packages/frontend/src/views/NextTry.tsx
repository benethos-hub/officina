/** Says when the next try of a password counts. Nothing when it counts now. */
export function NextTry({ wait }: { wait: number }) {
  if (wait === 0) return null;
  return (
    <p className="hint">
      The next try counts in {wait} {wait === 1 ? "second" : "seconds"}.
    </p>
  );
}
