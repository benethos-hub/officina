import { afterEach, expect, test, vi } from "vitest";

import { ask, onSignInNeeded, signedInAnew } from "./ask";

const modules = import.meta.glob<string>("../**/*.{ts,tsx}", {
  query: "?raw",
  import: "default",
  eager: true,
});

afterEach(() => {
  vi.unstubAllGlobals();
});

test("a request goes to the server as it is, and its answer comes back", async () => {
  const answer = new Response("fees", { status: 200 });
  const fetched = vi.fn(() => Promise.resolve(answer));
  vi.stubGlobal("fetch", fetched);
  const request = { method: "POST", body: "a" };
  expect(await ask("/api/projects", request)).toBe(answer);
  expect(fetched.mock.calls).toEqual([["/api/projects", request]]);
});

test("whoever listens is told that a sign-in is needed, and of no other refusal", async () => {
  const needed = vi.fn();
  const end = onSignInNeeded(needed);
  for (const status of [200, 403, 404, 429, 500]) {
    vi.stubGlobal("fetch", () => Promise.resolve(new Response(null, { status })));
    await ask("/api/projects");
  }
  expect(needed).not.toHaveBeenCalled();

  vi.stubGlobal("fetch", () => Promise.resolve(new Response(null, { status: 401 })));
  expect((await ask("/api/projects")).status).toBe(401);
  expect(needed).toHaveBeenCalledOnce();
  end();
  await ask("/api/projects");
  expect(needed).toHaveBeenCalledOnce();
});

test("a late answer from before a new sign-in does not ask for another one", async () => {
  const needed = vi.fn();
  const end = onSignInNeeded(needed);
  let arrive: (answer: Response) => void = () => undefined;
  vi.stubGlobal("fetch", () => new Promise<Response>((resolve) => (arrive = resolve)));
  const late = ask("/api/projects");
  signedInAnew();
  arrive(new Response(null, { status: 401 }));
  expect((await late).status).toBe(401);
  expect(needed).not.toHaveBeenCalled();
  end();
});

test("no other module of the interface asks the server by itself", () => {
  const asking = Object.entries(modules)
    .filter(([name]) => !/\.test\.tsx?$/.test(name))
    .filter(([, text]) => /\bfetch\s*\(/.test(text))
    .map(([name]) => name);
  expect(asking).toEqual(["./ask.ts"]);
});
