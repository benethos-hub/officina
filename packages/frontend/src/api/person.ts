// Whether a person is at the page, or whether it follows what happens by itself.

/** How long after an act of a person a request counts as caused by it. */
const LASTS = 10_000;
const ACTS = ["pointerdown", "keydown", "wheel", "hashchange"];

/** The page itself was opened by a person. */
let acted = Date.now();

/** Note that a person did something just now. */
export function notePerson() {
  acted = Date.now();
}

/** Watch for what a person does, until the returned function is called. */
export function watchPerson(): () => void {
  notePerson();
  for (const act of ACTS) window.addEventListener(act, notePerson, { capture: true, passive: true });
  return () => {
    for (const act of ACTS) window.removeEventListener(act, notePerson, { capture: true });
  };
}

/** Say whether a person did something a moment ago. */
export function isPersonThere(): boolean {
  return Date.now() - acted < LASTS;
}
