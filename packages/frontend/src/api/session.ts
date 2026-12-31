// Who is signed in, and the requests of the sign-in.
//
// The description of the API does not hold these requests yet. Their form stands here
// alone until it does, so that no page has to change with it.

import { ask } from "./ask";
import { RefusedError, post } from "./post";
import type { Second, Way } from "./secondFactor";

export interface User {
  id: string;
  name: string;
  administrator: boolean;
}

/** What the server says of the session of a browser. */
interface Session {
  /**
   * With `second_factor_due` the password was right, and the second step is missing. With
   * `password_due` a one-time password was used, and a new one is needed.
   */
  state: "nobody" | "second_factor_due" | "password_due" | "signed_in";
  user: User | null;
  users_exist: boolean;
  /** The ways of the second step. A server of an earlier version has none. */
  ways?: Way[];
  /** Whether the other requests need a user. */
  required: boolean;
}

/** How a browser stands with the server. */
export type Standing =
  /** A person is signed in. */
  | { at: "in"; user: User }
  /** The password was right. Now the person shows the second factor. */
  | { at: "second_step"; ways: Way[] }
  /** The person signed in with a one-time password and has to set one of their own. */
  | { at: "first_password"; user: User }
  /**
   * Nobody is signed in. Without `users_exist` there is nobody who could. `ended` says that a
   * sign-in ended before its second step.
   */
  | { at: "out"; users_exist: boolean; ended?: "second_step" }
  /** The server asks nobody to sign in. */
  | { at: "open" };

const SESSION = "/api/session";
const NO_SESSION = 401;

/** Ask how the browser stands. Throws when the server gives no answer to that. */
export async function readSession(signal: AbortSignal): Promise<Standing> {
  const answer = await ask(SESSION, { signal });
  // A server of an earlier version knows no users.
  if (answer.status === 404) return { at: "open" };
  if (!answer.ok) throw new Error("The server did not say who is signed in.");
  return standingIn(answer);
}

/** Sign in. Throws `RefusedError` when the server does not take the name or the password. */
export async function signIn(name: string, password: string): Promise<Standing> {
  return standingIn(await post(SESSION, { name, password }));
}

/** Show the second factor. The sign-in that waits for it ends after some minutes or tries. */
export async function showSecond(second: Second): Promise<Standing> {
  try {
    return await standingIn(await post(`${SESSION}/second-factor`, second));
  } catch (error) {
    if (!isWithoutSession(error)) throw error;
    return { at: "out", users_exist: true, ended: "second_step" };
  }
}

/** Set a password in place of the one-time one. The session can have ended meanwhile. */
export async function setFirstPassword(password: string): Promise<Standing> {
  try {
    return await standingIn(
      await post("/api/me/password", { new_password: password }, "PUT"),
    );
  } catch (error) {
    if (!isWithoutSession(error)) throw error;
    return { at: "out", users_exist: true };
  }
}

function isWithoutSession(error: unknown): boolean {
  return error instanceof RefusedError && error.status === NO_SESSION;
}

/** End the session. The server takes it also when the session ended before. */
export async function signOut(): Promise<void> {
  await post(SESSION, undefined, "DELETE");
}

async function standingIn(answer: Response): Promise<Standing> {
  const { state, user, users_exist, required, ways = [] } = (await answer.json()) as Session;
  if (state === "signed_in" && user !== null) return { at: "in", user };
  if (!required) return { at: "open" };
  if (state === "second_factor_due") return { at: "second_step", ways };
  if (state === "password_due" && user !== null) return { at: "first_password", user };
  return { at: "out", users_exist };
}
