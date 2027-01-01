// What the role of a user means for the pages.

import type { Role } from "../api/users";

/** Every page asks here. The server checks for itself what a user may do. */
export function isAdministrator({ role }: { role: Role }): boolean {
  return role === "administrator";
}
