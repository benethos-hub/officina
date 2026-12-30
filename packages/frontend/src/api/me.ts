// What belongs to the user who is signed in.
//
// The description of the API holds the password and the tokens. The form of the text and of
// the sessions stands here alone until it holds them too.

import { post } from "./post";
import type { components } from "./schema";
import type { User } from "./session";
import type { Proof } from "./users";

type Schemas = components["schemas"];

export interface Me extends User {
  /** What the agents of the user are told. Missing at a server that has no such text. */
  text?: string;
  password_set_at: string | null;
}

export interface OwnSession {
  id: string;
  /** What the browser sent of itself, as it is. */
  browser: string | null;
  began: string;
  last_used: string;
  /** It is the session of this page. */
  own: boolean;
}

export type Token = Schemas["Token"];

/** The most characters of the text and of the name of a token. */
export const MAX_TEXT = 10_000;
export const MAX_TOKEN_NAME = 60;

export const ME_PATH = "/api/me";

export async function changeText(text: string) {
  await post(ME_PATH, { text }, "PATCH");
}

export async function changePassword(new_password: string, proof: Proof) {
  const change: Schemas["PasswordChange"] = { proof, new_password };
  await post(`${ME_PATH}/password`, change, "PUT");
}

export async function endSession(id: string) {
  await post(`${ME_PATH}/sessions/${encodeURIComponent(id)}`, undefined, "DELETE");
}

export async function endOtherSessions() {
  await post(`${ME_PATH}/sessions`, undefined, "DELETE");
}

/** Make a token. What this gives is its value, which the server says this one time. */
export async function makeToken(name: string, days: number, proof: Proof): Promise<string> {
  const wished: Schemas["NewToken"] = { name, days, proof };
  const answer = await post(`${ME_PATH}/tokens`, wished);
  return ((await answer.json()) as Schemas["MadeToken"]).value;
}

export async function removeToken(id: string) {
  await post(`${ME_PATH}/tokens/${encodeURIComponent(id)}`, undefined, "DELETE");
}
