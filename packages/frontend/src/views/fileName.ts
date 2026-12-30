// The name of a file of a project, by the rule of the server.

/** The most characters of a name. */
export const MAX_NAME = 100;

const RULE = /^[A-Za-z0-9][A-Za-z0-9_-]*(\.[A-Za-z0-9_-]+)+$/;
// Windows opens a device in place of such a file, whatever its ending is.
const DEVICE = /^(con|prn|aux|nul|com\d|lpt\d)\./i;
// Letters that have a usual way of writing them without their mark.
const WRITTEN: [RegExp, string][] = [
  [/ä/g, "ae"],
  [/ö/g, "oe"],
  [/ü/g, "ue"],
  [/Ä/g, "Ae"],
  [/Ö/g, "Oe"],
  [/Ü/g, "Ue"],
  [/ß/g, "ss"],
];
const MARKS = /[\u0300-\u036f]/g;

/** Say why the server would refuse a name, or null when it takes it. */
export function whyNot(name: string): string | null {
  if (name === "") return "The file needs a name.";
  if (name.length > MAX_NAME) {
    return `A name has at most ${String(MAX_NAME)} characters.`;
  }
  if (!RULE.test(name)) {
    return "A name is one word with an ending, such as fees.csv. It takes letters without marks, digits, hyphens and underscores.";
  }
  if (DEVICE.test(name)) return "Windows keeps this name for a device.";
  return null;
}

/** The last ending of a name in small letters, without its point. Empty without one. */
export function endingOf(name: string): string {
  const at = name.lastIndexOf(".");
  return at < 0 ? "" : name.slice(at + 1).toLowerCase();
}

/**
 * Offer a name that the server takes, as close to the given one as it gets.
 *
 * A name without an ending stays without one, since nobody knows which it is.
 * An ending alone gets the word `file` before it.
 */
export function fittingName(given: string): string {
  let name = given.trim();
  for (const [letter, written] of WRITTEN) name = name.replace(letter, written);
  name = name
    .normalize("NFKD")
    .replace(MARKS, "")
    .replace(/[^A-Za-z0-9._-]+/g, "-");
  const parts = name.split(".").map((part) => part.replace(/^-+|-+$/g, ""));
  // A name begins with a letter or a digit. What stands before one is dropped.
  let dropped = false;
  while (parts[0] !== undefined) {
    const first = parts[0].replace(/^[_-]+/, "");
    if (first !== "") {
      parts[0] = first;
      break;
    }
    parts.shift();
    dropped = true;
  }
  const kept = parts.filter((part) => part !== "");
  const [only] = kept;
  if (only === undefined) return "";
  // An ending alone is no name, so it gets a word before it.
  name = kept.length === 1 && dropped ? `file.${only}` : kept.join(".");
  if (DEVICE.test(name)) name = `file-${name}`;
  return shortened(name);
}

/** Cut the part before the last ending, so the ending stays. */
function shortened(name: string): string {
  if (name.length <= MAX_NAME) return name;
  const at = name.lastIndexOf(".");
  if (at <= 0) return name.slice(0, MAX_NAME);
  const ending = name.slice(at);
  const room = MAX_NAME - ending.length;
  return room > 0 ? name.slice(0, room).replace(/[.]+$/, "") + ending : name;
}
