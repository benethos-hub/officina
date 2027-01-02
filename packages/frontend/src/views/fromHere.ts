// The way to another page after an answer of the server.

/**
 * Remember the page that is open, and return the way from it to another one.
 *
 * It is called before a request. Whoever went to another page while that was under way
 * stays there. With "replace" the way back leads past the page that was open.
 */
export function fromHere(): (address: string, how?: "replace") => void {
  const here = window.location.hash;
  return (address, how) => {
    if (window.location.hash !== here) return;
    if (how === "replace") window.location.replace(address);
    else window.location.hash = address;
  };
}
