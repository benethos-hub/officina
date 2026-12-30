/**
 * Write out each character that nobody sees or that changes the order of
 * others. A command could look harmless with them.
 */
export function showHidden(text: string): string {
  return text.replace(/[^\P{C}\n\t]|[^\P{Z} ]/gu, (character) => {
    const code = character.codePointAt(0) ?? 0;
    return `\\u{${code.toString(16)}}`;
  });
}
