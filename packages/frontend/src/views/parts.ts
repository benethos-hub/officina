/** The positions that one part spans. A run of a usual length is one or two parts. */
const PART = 500;

/**
 * Split what a long run holds into parts, by the position of its events. The style
 * `part` lets the browser leave out each one that is out of sight. An event stays in
 * its part when a filter takes others away.
 */
export function inParts<One extends { position: number }>(all: One[]): [number, One[]][] {
  const parts = new Map<number, One[]>();
  for (const one of all) {
    const number = Math.floor(one.position / PART);
    const part = parts.get(number);
    if (part === undefined) parts.set(number, [one]);
    else part.push(one);
  }
  return [...parts];
}
