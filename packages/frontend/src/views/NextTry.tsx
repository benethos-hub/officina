/** From here on the time stands in minutes, since nobody watches so many seconds. */
const IN_MINUTES = 120;

/** Says when the next try of a password counts. Nothing when it counts now. */
export function NextTry({ wait }: { wait: number }) {
  if (wait === 0) return null;
  return <p className="hint">The next try counts in {say(wait)}.</p>;
}

function say(wait: number): string {
  if (wait >= IN_MINUTES) return `${String(Math.ceil(wait / 60))} minutes`;
  return wait === 1 ? "1 second" : `${String(wait)} seconds`;
}
