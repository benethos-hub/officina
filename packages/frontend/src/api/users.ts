// The users of the server and the record of what happened to their accounts.

import { post } from "./post";
import type { components } from "./schema";

type Schemas = components["schemas"];

/**
 * What shows that the person at the page is the one who signed in. A user with a second factor
 * shows both.
 */
export type Proof = Schemas["Proof"];
/** What a user may do. */
export type Role = Schemas["Role"];
/** A user as an administrator sees them. */
export type Account = Schemas["Account"];
/** A password that the server says this one time. No page keeps it. */
export type OneTime = Schemas["OneTimePassword"];
/** A user as every other user sees them. */
export type ActiveUser = Schemas["ActiveUser"];
/** One thing that happened to an account. */
export type SignInEntry = Schemas["SignInEntry"];
/** A part of the record, the newest first. */
export type SignInPage = Schemas["SignInPage"];

export const USERS_PATH = "/api/users";
export const ACTIVE_USERS_PATH = "/api/users/active";

function pathOf(id: string, part = ""): string {
  return `${USERS_PATH}/${encodeURIComponent(id)}${part}`;
}

export async function makeUser(name: string, role: Role, proof: Proof): Promise<OneTime> {
  const user: Schemas["NewUser"] = { name, role, proof };
  const answer = await post(USERS_PATH, user);
  return (await answer.json()) as OneTime;
}

export async function giveOneTimePassword(id: string, proof: Proof): Promise<OneTime> {
  const answer = await post(pathOf(id, "/password"), { proof });
  return (await answer.json()) as OneTime;
}

async function change(id: string, what: Schemas["UserChange"]) {
  await post(pathOf(id), what, "PATCH");
}

export async function renameUser(id: string, name: string, proof: Proof) {
  await change(id, { name, proof });
}

export async function giveRole(id: string, role: Role, proof: Proof) {
  await change(id, { role, proof });
}

/** It needs no proof, so that a user can be shut out at once. */
export async function switchOff(id: string) {
  await change(id, { switched_off: true });
}

export async function switchOn(id: string, proof: Proof) {
  await change(id, { switched_off: false, proof });
}

export async function takeSecondFactors(id: string, proof: Proof) {
  await post(pathOf(id, "/second-factor"), { proof }, "DELETE");
}

export async function endAll(id: string, what: "sessions" | "tokens") {
  await post(pathOf(id, `/${what}`), undefined, "DELETE");
}

/**
 * Nothing brings the user back, so an open session alone is not enough for it. `nextOwner` is
 * the user who gets their projects, or null when they own none.
 */
export async function removeUser(id: string, proof: Proof, nextOwner: string | null) {
  const removal = nextOwner === null ? { proof } : { proof, next_owner: nextOwner };
  await post(pathOf(id), removal, "DELETE");
}
