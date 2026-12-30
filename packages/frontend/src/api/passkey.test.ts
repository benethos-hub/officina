import { afterEach, expect, test, vi } from "vitest";

import { answerWith, makeWith, placeOfPasskeys } from "./passkey";

afterEach(() => {
  vi.unstubAllGlobals();
});

/** A browser with a device that does what a test says. */
function giveDevice(device: () => Promise<unknown>) {
  const parse = (options: unknown) => ({ parsed: options });
  vi.stubGlobal("PublicKeyCredential", {
    parseRequestOptionsFromJSON: parse,
    parseCreationOptionsFromJSON: parse,
  });
  const get = vi.fn(device);
  vi.stubGlobal("navigator", { credentials: { get, create: get } });
  return get;
}

test.each([
  ["http://localhost:5173/#/profile", true, "here"],
  ["https://officina.example/", true, "here"],
  // The address in numbers of this machine has a name.
  ["http://127.0.0.1:5173/#/profile", true, "http://localhost:5173/#/profile"],
  ["http://192.0.2.17:5173/", false, null],
  ["https://192.0.2.17/", true, null],
  ["http://officina.example/", false, null],
])("at %s a passkey works: %s", (address, safe, place) => {
  vi.stubGlobal("PublicKeyCredential", {});
  vi.stubGlobal("isSecureContext", safe);
  expect(placeOfPasskeys(new URL(address) as unknown as Location)).toBe(place);
});

test("a browser that knows no passkeys has no place for them", () => {
  vi.stubGlobal("isSecureContext", true);
  expect(placeOfPasskeys(new URL("http://localhost/") as unknown as Location)).toBeNull();
});

test("the device gets what the server asks, and its answer goes on as it is", async () => {
  const get = giveDevice(() => Promise.resolve({ toJSON: () => ({ id: "k" }) }));
  const options = { challenge: "c" };
  expect(await answerWith(options)).toEqual({ id: "k" });
  expect(get).toHaveBeenCalledWith({ publicKey: { parsed: options } });
});

test("a device that does not do it says so in a sentence", async () => {
  giveDevice(() => Promise.reject(new DOMException("no", "NotAllowedError")));
  await expect(answerWith({ challenge: "c" })).rejects.toThrow(/^The device did not do it\./);
  giveDevice(() => Promise.resolve(null));
  await expect(answerWith({ challenge: "c" })).rejects.toThrow(/^The device did not do it\./);
  giveDevice(() => Promise.reject(new DOMException("no", "InvalidStateError")));
  // What the device cannot read is no failure of the connection to the server.
  vi.stubGlobal("PublicKeyCredential", {});
  await expect(answerWith({ challenge: "c" })).rejects.toThrow(/^The device did not do it\./);
  giveDevice(() => Promise.reject(new DOMException("no", "InvalidStateError")));
  const made = makeWith({} as PublicKeyCredentialCreationOptionsJSON);
  await expect(made).rejects.toThrow("This device has a passkey for you already.");
});
