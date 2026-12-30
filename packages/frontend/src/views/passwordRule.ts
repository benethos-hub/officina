// What a password has to be, as the server has it.

export const SHORTEST = 15;
export const LONGEST = 256;

/** Say what a new password still lacks. It says nothing of its quality. */
export function sayLength(password: string): string {
  if (password === "") {
    return `At least ${String(SHORTEST)} characters. A few words in a row do well. It needs no digits and no signs.`;
  }
  const lacking = SHORTEST - Array.from(password).length;
  if (lacking <= 0) return "Long enough.";
  return `${String(lacking)} more ${lacking === 1 ? "character" : "characters"}.`;
}
