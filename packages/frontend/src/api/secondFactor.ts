// The second factor: the second step of the sign-in, and the devices and apps of a user.
//
// The description of the API does not hold these requests yet. Their form stands here
// alone until it does.

import { answerWith, makeWith } from "./passkey";
import type { PasskeyAnswer, PasskeyMade } from "./passkey";
import { post } from "./post";
import type { Proof } from "./users";

/** A way to show the second factor. */
export type Way = "passkey" | "code" | "recovery_code";

/** What a person shows. It holds one of the three. */
export interface Second {
  code?: string;
  recovery_code?: string;
  passkey?: PasskeyAnswer;
}

/** A device or an app of a user. */
export interface Factor {
  id: string;
  name: string;
  added: string;
  last_used: string | null;
}

/** The second factor of the user who is signed in. */
export interface SecondFactor {
  /** Each holds a passkey. A server that takes no passkeys leaves them out. */
  devices?: Factor[];
  /** Each shows codes. */
  apps: Factor[];
  recovery_codes_left: number;
  /** Whether the server can store one at all. */
  possible: boolean;
}

/** What an app needs to show codes. The server says it this one time. */
export interface AppSecret {
  secret: string;
  /** A picture of the secret for the camera, as the address of an image. */
  picture: string;
}

/** The most devices of a user, and the most apps. */
export const MAX_FACTORS = 10;
export const MAX_FACTOR_NAME = 60;

export const FACTOR_PATH = "/api/me/second-factor";
/** What a passkey answers to: in the sign-in, and at a request that needs a proof. */
export const CHALLENGE_OF_SIGN_IN = "/api/session/second-factor/passkey";
export const CHALLENGE_OF_PROOF = `${FACTOR_PATH}/passkey`;

/** Let a device of the person answer to the server. The device asks the person. */
export async function askDevice(challenge: string): Promise<PasskeyAnswer> {
  const answer = await post(challenge);
  return answerWith((await answer.json()) as PublicKeyCredentialRequestOptionsJSON);
}

/**
 * Add a device under a name. With the first device or app the server gives recovery codes,
 * which it says this one time. Otherwise this gives null.
 */
export async function addDevice(name: string, proof: Proof): Promise<string[] | null> {
  const begun = await post(`${FACTOR_PATH}/devices/begin`, { proof });
  const options = (await begun.json()) as PublicKeyCredentialCreationOptionsJSON;
  const passkey: PasskeyMade = await makeWith(options);
  return codesIn(await post(`${FACTOR_PATH}/devices`, { name, passkey }));
}

/** Begin to add an app. The server stores it with the first right code. */
export async function beginApp(proof: Proof): Promise<AppSecret> {
  return (await post(`${FACTOR_PATH}/apps/begin`, { proof })).json() as Promise<AppSecret>;
}

/** Add the app that was begun. It gives what `addDevice` gives. */
export async function addApp(name: string, code: string): Promise<string[] | null> {
  return codesIn(await post(`${FACTOR_PATH}/apps`, { name, code }));
}

export async function removeFactor(kind: "devices" | "apps", id: string, proof: Proof) {
  await post(`${FACTOR_PATH}/${kind}/${encodeURIComponent(id)}`, { proof }, "DELETE");
}

/** Make new recovery codes. The old ones hold no longer. */
export async function makeRecoveryCodes(proof: Proof): Promise<string[]> {
  return (await codesIn(await post(`${FACTOR_PATH}/recovery-codes`, { proof }))) ?? [];
}

async function codesIn(answer: Response): Promise<string[] | null> {
  return ((await answer.json()) as { codes: string[] | null }).codes;
}
