// The one way to ask the server for something. It notices when a person has to sign in.

type Listener = () => void;

/** How the server says that a request came without a session that counts. */
const NO_SESSION = 401;

const listeners = new Set<Listener>();
/** How often a person signed in while this page was open. */
let signedIn = 0;

/**
 * Ask the server, as `fetch` does. Every request of the interface goes this way. When the
 * server asks for a sign-in, whoever listens is told.
 */
export async function ask(path: string, request?: RequestInit): Promise<Response> {
  const before = signedIn;
  const answer = await fetch(path, request);
  // An answer to a request from before the newest sign-in says nothing about that one.
  if (answer.status === NO_SESSION && before === signedIn) {
    for (const listener of listeners) listener();
  }
  return answer;
}

/** Call a function each time a sign-in is needed, until the returned one is called. */
export function onSignInNeeded(listener: Listener): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** A person signed in. What was asked before that no longer counts. */
export function signedInAnew() {
  signedIn += 1;
}
