/**
 * Say a size in bytes in words. The units count in thousands, as the limits of
 * the server do.
 */
export function saySize(bytes: number): string {
  if (bytes === 1) return "1 byte";
  if (bytes < 1_000) return `${String(bytes)} bytes`;
  if (bytes < 1_000_000) return `${inUnits(bytes / 1_000)} kB`;
  return `${inUnits(bytes / 1_000_000)} MB`;
}

/** One digit behind the point while the number is small. */
function inUnits(value: number): string {
  return value < 10 ? value.toFixed(1) : String(Math.round(value));
}
