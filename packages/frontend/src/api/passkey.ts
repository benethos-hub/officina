// Passkeys: how the browser asks a device of the person.

import { RefusedError } from "./post";

/** What a device gives to the server. The page hands it on as it is. */
export type PasskeyAnswer = object;
export type PasskeyMade = object;

const NOT_DONE = "The device did not do it. Try again, or take another way.";

/**
 * Whether a page at this address can use a passkey, or the address where it can. Browsers take
 * one under a name with HTTPS and under `localhost`, and none under an address in numbers.
 * `HERE` stands for the address of the page. Null means that no address of this server is
 * known where it works.
 */
export function placeOfPasskeys(at: Location = window.location): string | null {
  const { hostname, protocol, port, pathname, hash } = at;
  if (LOOPBACK.test(hostname)) {
    return `${protocol}//localhost${port === "" ? "" : `:${port}`}${pathname}${hash}`;
  }
  if (NUMBERS.test(hostname) || !window.isSecureContext) return null;
  return "PublicKeyCredential" in window ? HERE : null;
}

/** This address takes passkeys. */
export const HERE = "here";

const LOOPBACK = /^(127\.\d+\.\d+\.\d+|\[::1\])$/;
const NUMBERS = /^(\d+\.\d+\.\d+\.\d+|\[.*\])$/;

/** Let a device answer to the server with a passkey that it has. */
export function answerWith(
  options: PublicKeyCredentialRequestOptionsJSON,
): Promise<PasskeyAnswer> {
  return asked(() => {
    const publicKey = PublicKeyCredential.parseRequestOptionsFromJSON(options);
    return navigator.credentials.get({ publicKey });
  });
}

/** Let a device make a passkey for this server. */
export function makeWith(
  options: PublicKeyCredentialCreationOptionsJSON,
): Promise<PasskeyMade> {
  return asked(() => {
    const publicKey = PublicKeyCredential.parseCreationOptionsFromJSON(options);
    return navigator.credentials.create({ publicKey });
  });
}

async function asked(device: () => Promise<Credential | null>): Promise<object> {
  let given: Credential | null;
  try {
    given = await device();
  } catch (error) {
    const known = error instanceof DOMException && error.name === "InvalidStateError";
    throw new RefusedError(known ? "This device has a passkey for you already." : NOT_DONE);
  }
  if (given === null) throw new RefusedError(NOT_DONE);
  return (given as PublicKeyCredential).toJSON() as object;
}
