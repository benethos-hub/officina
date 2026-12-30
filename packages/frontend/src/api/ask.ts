// The one way to ask the server for something. It notices when a person has to sign in.

import { isPersonThere } from "./person";

type Listener = () => void;

/** How the server says that a request came without a session that counts. */
const NO_SESSION = 401;
/** Says that the page loads something by itself. That does not keep a session alive. */
const FOLLOWS = { "Officina-Follows": "1" };

const needed = new Set<Listener>();
const entered = new Set<Listener>();
/** How often a person signed in while this page was open. */
let signedIn = 0;

/**
 * Ask the server, as `fetch` does. Every request of the interface goes this way. When the
 * server asks for a sign-in, whoever listens is told.
 */
export async function ask(path: string, request?: RequestInit): Promise<Response> {
  const before = signedIn;
  const isRead = request?.method === undefined;
  const answer = await fetch(
    path,
    isRead && !isPersonThere() ? { ...request, headers: FOLLOWS } : request,
  );
  // An answer to a request from before the newest sign-in says nothing about that one.
  if (answer.status === NO_SESSION && before === signedIn) signInNeeded();
  return answer;
}

/** The server ended the session. A live connection learns it without a request. */
export function signInNeeded() {
  for (const listener of [...needed]) listener();
}

/** Call a function each time a sign-in is needed, until the returned one is called. */
export function onSignInNeeded(listener: Listener): () => void {
  return kept(needed, listener);
}

/** A person signed in. What was asked before that no longer counts. */
export function signedInAnew() {
  signedIn += 1;
  for (const listener of [...entered]) listener();
}

/** Call a function each time a person signed in, until the returned one is called. */
export function onSignedIn(listener: Listener): () => void {
  return kept(entered, listener);
}

function kept(listeners: Set<Listener>, listener: Listener): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}
