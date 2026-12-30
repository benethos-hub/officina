// The name of a browser, made from the text that it sends of itself.

/** The first that fits counts, since most browsers also name the ones they stem from. */
const BROWSERS = [
  [/\bEdgA?\/|\bEdgiOS\//, "Edge"],
  [/\bOPR\//, "Opera"],
  [/\bFirefox\/|\bFxiOS\//, "Firefox"],
  [/\bChrome\/|\bCriOS\//, "Chrome"],
  [/\bSafari\//, "Safari"],
] as const;

const SYSTEMS = [
  [/\biPhone\b/, "an iPhone"],
  [/\biPad\b/, "an iPad"],
  [/\bAndroid\b/, "Android"],
  [/\bWindows\b/, "Windows"],
  [/\bMac OS X\b/, "a Mac"],
  [/\bLinux\b/, "Linux"],
] as const;

/** Say it as "Firefox on Linux". What is not known is left out or called unknown. */
export function nameOfBrowser(sent: string | null): string {
  const text = sent ?? "";
  const browser = BROWSERS.find(([sign]) => sign.test(text))?.[1] ?? "An unknown browser";
  const system = SYSTEMS.find(([sign]) => sign.test(text))?.[1];
  return system === undefined ? browser : `${browser} on ${system}`;
}
