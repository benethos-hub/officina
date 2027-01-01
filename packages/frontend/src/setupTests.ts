// What every test needs that the stand-in for a browser does not have.

import { vi } from "vitest";

import { FakeDialog } from "./blocks/fakeDialog";
import { FakeGrowth } from "./blocks/fakeGrowth";
import { FakeSight } from "./blocks/fakeSight";
import { FakeBeside } from "./views/fakeBeside";

// The tests write numbers and times as American English does, whatever the machine has.
// Many of them expect "20 of 45" in those digits, and a runner of a CI has that language.
// No variable of the environment can set it: Node takes it from the system on Windows.
for (const [prototype, name] of [
  [Number.prototype, "toLocaleString"],
  [Date.prototype, "toLocaleString"],
  [Date.prototype, "toLocaleDateString"],
  [Date.prototype, "toLocaleTimeString"],
] as const) {
  const write = Reflect.get(prototype, name) as (language: unknown, options?: object) => string;
  Reflect.set(prototype, name, function (this: unknown, language?: unknown, options?: object) {
    return write.call(this, language ?? "en-US", options);
  });
}

// A history watches its own growth. No test has to say so.
Object.assign(globalThis, { ResizeObserver: FakeGrowth });
// What waits until it comes near is near, unless a test says otherwise.
Object.assign(globalThis, { IntersectionObserver: FakeSight });
// It has no workers. This one formats a long text, and the answer comes a moment later.
Object.assign(globalThis, { Worker: FakeBeside });
// Nothing has a place there, so nothing comes into sight.
Object.assign(Element.prototype, { scrollIntoView: () => undefined });
// Its `dialog` has no way to be shown.
Object.assign(HTMLDialogElement.prototype, FakeDialog);

// The entrance names the user for the pages below it. A test that shows a page without the
// entrance and names no user gets this one.
vi.mock("./live/session", async (original) => {
  const { use } = await import("react");
  const session = await original<typeof import("./live/session")>();
  const reader = { id: "reader", name: "Reader", role: "administrator" } as const;
  return { ...session, useUser: () => use(session.UserContext) ?? reader };
});
