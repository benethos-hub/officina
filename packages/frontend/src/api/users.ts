// The users of the server and the record of what happened to their accounts.
//
// The description of the API does not hold these requests yet. Their form stands here
// alone until it does.

import { post } from "./post";
import type { Second } from "./secondFactor";
import type { User } from "./session";

/**
 * What shows that the person at the page is the one who signed in. A user with a second factor
 * shows both.
 */
export interface Proof extends Second {
  password: string;
}

/** A user as an administrator sees them. */
export interface Account extends User {
  /** With `password_due` they have a one-time password and did not set their own yet. */
  state: "active" | "password_due" | "switched_off";
  one_time_until: string | null;
  password_set_at: string | null;
  last_sign_in: string | null;
  /** How many sessions are open. */
  sessions: number;
  /** The names of the tokens and of the devices. */
  tokens: string[];
  second_factors: string[];
}

/** A password that the server says this one time. No page keeps it. */
export interface OneTime {
  password: string;
  until: string;
}

/** Somebody in the record. The name goes when the user is removed. */
export interface Named {
  id: string;
  name: string | null;
}

/** One thing that happened to an account. */
export interface SignInEntry {
  number: number;
  time: string;
  kind: string;
  /** Null for a name that nobody has. */
  user: Named | null;
  address: string;
  /** Who did it, when that was somebody else. */
  by: Named | null;
  /** The name of a token or of a device. */
  about: string | null;
}

/** A part of the record, the newest first. */
export interface SignInPage {
  entries: SignInEntry[];
  older: boolean;
  total: number;
}

export const USERS_PATH = "/api/users";

function pathOf(id: string, part = ""): string {
  return `${USERS_PATH}/${encodeURIComponent(id)}${part}`;
}

export async function makeUser(
  name: string,
  administrator: boolean,
  proof: Proof,
): Promise<OneTime> {
  const answer = await post(USERS_PATH, { name, administrator, proof });
  return (await answer.json()) as OneTime;
}

export async function giveOneTimePassword(id: string, proof: Proof): Promise<OneTime> {
  const answer = await post(pathOf(id, "/password"), { proof });
  return (await answer.json()) as OneTime;
}

export async function renameUser(id: string, name: string, proof: Proof) {
  await post(pathOf(id), { name, proof }, "PATCH");
}

export async function markAdministrator(id: string, administrator: boolean, proof: Proof) {
  await post(pathOf(id), { administrator, proof }, "PATCH");
}

/** It needs no proof, so that a user can be shut out at once. */
export async function switchOff(id: string) {
  await post(pathOf(id), { switched_off: true }, "PATCH");
}

export async function switchOn(id: string, proof: Proof) {
  await post(pathOf(id), { switched_off: false, proof }, "PATCH");
}

export async function takeSecondFactors(id: string, proof: Proof) {
  await post(pathOf(id, "/second-factor"), { proof }, "DELETE");
}

export async function endAll(id: string, what: "sessions" | "tokens") {
  await post(pathOf(id, `/${what}`), undefined, "DELETE");
}

/** Nothing brings the user back, so an open session alone is not enough for it. */
export async function removeUser(id: string, proof: Proof) {
  await post(pathOf(id), { proof }, "DELETE");
}
