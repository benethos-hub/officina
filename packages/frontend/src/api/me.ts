// What belongs to the user who is signed in.

import { post } from "./post";
import type { components } from "./schema";
import type { Proof } from "./users";

type Schemas = components["schemas"];

export type Me = Schemas["OwnUser"];
export type OwnSession = Schemas["OwnSession"];
export type Token = Schemas["Token"];

/** The most characters of the text and of the name of a token. */
export const MAX_TEXT = 10_000;
export const MAX_TOKEN_NAME = 60;

export const ME_PATH = "/api/me";

export async function changeText(text: string) {
  const change: Schemas["OwnUserChange"] = { text };
  await post(ME_PATH, change, "PATCH");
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
