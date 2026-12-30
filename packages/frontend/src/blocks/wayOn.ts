// Whether a person went on from another page, so that the next title takes the focus.

let wentOn = false;

/** Call it when the address changes. */
export function noteWayOn() {
  wentOn = true;
}

/** Say it once for each way. The first page of all takes no focus. */
export function takeWayOn(): boolean {
  const was = wentOn;
  wentOn = false;
  return was;
}
