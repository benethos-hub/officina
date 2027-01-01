// The links of a project, by the rule of the server.

import type { ProjectLink } from "../api/types";

/** The most links of a project. */
export const MAX_LINKS = 20;
/** The most characters of the name of a link. */
export const MAX_NAME = 100;
/** The most characters of an address. */
export const MAX_ADDRESS = 2_000;

const NAME = /^[A-Za-z0-9][A-Za-z0-9._-]*$/;
// The parts of a workplace. The tools for files take a link in the place of one.
const PARTS = new Set(["working-copy", "temp", "skills"]);
// What can be seen in ASCII alone, as an address is when it is sent.
const ADDRESS = /^https?:\/\/[!-~]+$/;

/**
 * Say why the server would refuse a link, or null when it takes it. Nothing is said of a
 * field that is still empty. `taken` are the names of the other links.
 */
export function whyNot({ name, address }: ProjectLink, taken: string[]): string | null {
  const wrong = name === "" ? null : wrongName(name, taken);
  return wrong ?? (address === "" ? null : wrongAddress(address));
}

function wrongName(name: string, taken: string[]): string | null {
  if (name.length > MAX_NAME) {
    return `A name has at most ${String(MAX_NAME)} characters.`;
  }
  if (!NAME.test(name) || name.includes("..")) {
    return `"${name}" is no name of a link. A name is one word of letters, digits, points, hyphens and underscores, and it begins with a letter or a digit.`;
  }
  if (PARTS.has(name.toLowerCase())) {
    return `"${name}" is the name of a part of a workplace. A link needs another one.`;
  }
  return taken.includes(name) ? `The project has a link ${name} already.` : null;
}

function wrongAddress(address: string): string | null {
  if (address.length > MAX_ADDRESS) {
    return `An address has at most ${String(MAX_ADDRESS)} characters.`;
  }
  if (!ADDRESS.test(address)) {
    return "The address begins with http:// or https:// and holds no space and no letter with a mark.";
  }
  // The part between the two strokes and the path: a host, with a port or without.
  const authority = /^https?:\/\/([^/?#]*)/.exec(address)?.[1] ?? "";
  const host = authority.slice(authority.lastIndexOf("@") + 1);
  const parts = URL.parse(address);
  if (host === "" || host.startsWith(":") || parts === null || parts.port === "0") {
    return "The address names no host.";
  }
  if (authority.includes("@")) {
    return "The address holds a name or a password. A link takes none.";
  }
  return null;
}
