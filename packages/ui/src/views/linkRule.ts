// The links of a project, by the rule of the server.

import type { ProjectLink } from "../api/types";

/** The most links of a project. */
export const MAX_LINKS = 20;
const MAX_NAME = 100;
const MAX_ADDRESS = 2_000;

const NAME = /^[A-Za-z0-9][A-Za-z0-9._-]*$/;
// What can be seen in ASCII alone, as an address is when it is sent.
const ADDRESS = /^https?:\/\/[!-~]+$/;

/** Say why the server would refuse the links, or null when it takes them. */
export function whyNot(links: ProjectLink[]): string | null {
  if (links.length > MAX_LINKS) {
    return `A project names at most ${String(MAX_LINKS)} links.`;
  }
  for (const link of links) {
    const wrong = wrongName(link.name) ?? wrongAddress(link);
    if (wrong !== null) return wrong;
  }
  if (new Set(links.map((one) => one.name)).size < links.length) {
    return "Two links have the same name.";
  }
  return null;
}

function wrongName(name: string): string | null {
  if (name === "") return "Each link needs a name.";
  if (name.length > MAX_NAME) {
    return `A name has at most ${String(MAX_NAME)} characters.`;
  }
  if (!NAME.test(name) || name.includes("..")) {
    return `"${name}" is no name of a link. A name is one word of letters, digits, points, hyphens and underscores, and it begins with a letter or a digit.`;
  }
  return null;
}

function wrongAddress({ name, address }: ProjectLink): string | null {
  if (address === "") return `The link ${name} needs an address.`;
  if (address.length > MAX_ADDRESS) {
    return `The address of ${name} has more than ${String(MAX_ADDRESS)} characters.`;
  }
  if (!ADDRESS.test(address)) {
    return `The address of ${name} begins with http:// or https:// and holds no space and no letter with a mark.`;
  }
  // The part between the two strokes and the path: a host, with a port or without.
  const authority = /^https?:\/\/([^/?#]*)/.exec(address)?.[1] ?? "";
  const host = authority.slice(authority.lastIndexOf("@") + 1);
  const parts = URL.parse(address);
  if (host === "" || host.startsWith(":") || parts === null || parts.port === "0") {
    return `The address of ${name} names no host.`;
  }
  if (authority.includes("@")) {
    return `The address of ${name} holds a name or a password. A link takes none.`;
  }
  return null;
}
