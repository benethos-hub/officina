/** Say where a thread starts when no branch is named. */
export function startsAt(remote: string): string {
  return remote.trim() === ""
    ? "what is checked out"
    : "the branch that the remote names";
}
