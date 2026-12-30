import { MAX_FILE } from "../live/files";

/**
 * Say a size in bytes in words. The units count in thousands, as the limits of
 * the server do.
 */
export function saySize(bytes: number): string {
  if (bytes === 1) return "1 byte";
  if (bytes < 1_000) return `${String(bytes)} bytes`;
  // The next unit begins where this one would be rounded to a thousand.
  if (bytes < 999_500) return `${inUnits(bytes / 1_000)} kB`;
  if (bytes < 999_500_000) return `${inUnits(bytes / 1_000_000)} MB`;
  return `${inUnits(bytes / 1_000_000_000)} GB`;
}

/** Say why the server would refuse a file of this size, or null when it takes it. */
export function whyTooLarge(bytes: number): string | null {
  if (bytes <= MAX_FILE) return null;
  return `The file has ${saySize(bytes)}. A file has at most ${saySize(MAX_FILE)}.`;
}

/** One digit behind the point while the number is small, unless it is a nought. */
function inUnits(value: number): string {
  return String(value < 9.95 ? Math.round(value * 10) / 10 : Math.round(value));
}
