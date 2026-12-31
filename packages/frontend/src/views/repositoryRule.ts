// The repository of a project, the branch that its threads start at and its remote, by
// the rule of the server.

/** The most characters of the name of a repository. */
export const MAX_REPOSITORY = 100;
/** The most characters of the name of a branch. */
export const MAX_BRANCH = 250;
/** The most characters of the address of a remote. */
export const MAX_REMOTE = 500;

const REPOSITORY = /^[A-Za-z0-9][A-Za-z0-9._-]*$/;
const BRANCH = /^[A-Za-z0-9_][A-Za-z0-9_./+-]*$/;
// A host, with a port or without, and the path of the repository behind it.
const REMOTE =
  /^https?:\/\/[A-Za-z0-9][A-Za-z0-9.-]*(:[0-9]{1,5})?(\/[A-Za-z0-9._~%+-]+)+$/;

/** What a form holds of a repository. An empty field names nothing. */
export interface Named {
  repository?: string;
  branch?: string;
  remote?: string;
}

/**
 * Say why the server would refuse what a form names, or null when it takes it. Nothing
 * is said of a field that is empty.
 */
export function whyNot({ repository = "", branch = "", remote = "" }: Named): string | null {
  return (
    (repository === "" ? null : wrongRepository(repository)) ??
    (branch === "" ? null : wrongBranch(branch)) ??
    (remote === "" ? null : wrongRemote(remote))
  );
}

function wrongRepository(name: string): string | null {
  if (name.length > MAX_REPOSITORY) {
    return `The name of a repository has at most ${String(MAX_REPOSITORY)} characters.`;
  }
  if (!REPOSITORY.test(name) || name.includes("..")) {
    return `"${name}" is no name of a repository. A name is one word of letters, digits, points, hyphens and underscores, and it begins with a letter or a digit.`;
  }
  return null;
}

function wrongBranch(name: string): string | null {
  if (name.length > MAX_BRANCH) {
    return `The name of a branch has at most ${String(MAX_BRANCH)} characters.`;
  }
  if (!BRANCH.test(name)) {
    return `"${name}" is no name of a branch. A name takes letters, digits and the signs _ . / + -, and it begins with a letter, a digit or an underscore.`;
  }
  const parts = name.split("/");
  const refused = (part: string) =>
    part === "" || part.startsWith(".") || part.endsWith(".") || part.endsWith(".lock");
  if (name.includes("..") || parts.some(refused)) {
    return `Git takes no branch with the name "${name}". No part between two strokes is empty, begins with a point, or ends with a point or with .lock, and no two points follow each other.`;
  }
  return null;
}

function wrongRemote(address: string): string | null {
  if (address.length > MAX_REMOTE) {
    return `The address of a remote has at most ${String(MAX_REMOTE)} characters.`;
  }
  if (!/^https?:\/\//.test(address)) {
    return "The address of a remote begins with http:// or https://.";
  }
  const authority = /^https?:\/\/([^/?#]*)/.exec(address)?.[1] ?? "";
  if (authority.includes("@")) {
    return "The address holds a name or a password. It takes none. The settings of the project take the credential.";
  }
  if (!REMOTE.test(address)) {
    return "The address names a host and the path of the repository, such as https://git.example.org/team/parking. It takes letters without marks, digits and the signs . _ ~ % + -, and no stroke at its end.";
  }
  if (address.split("/").some((part) => part === "." || part === "..")) {
    return "The address leads to another place than it says. No part of it is one point or two points alone.";
  }
  return null;
}
