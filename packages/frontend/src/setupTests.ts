// What every test needs that the stand-in for a browser does not have.

import { vi } from "vitest";

import { FakeDialog } from "./blocks/fakeDialog";
import { FakeGrowth } from "./blocks/fakeGrowth";
import { FakeSight } from "./blocks/fakeSight";

// A history watches its own growth. No test has to say so.
Object.assign(globalThis, { ResizeObserver: FakeGrowth });
// What waits until it comes near is near, unless a test says otherwise.
Object.assign(globalThis, { IntersectionObserver: FakeSight });
// Nothing has a place there, so nothing comes into sight.
Object.assign(Element.prototype, { scrollIntoView: () => undefined });
// Its `dialog` has no way to be shown.
Object.assign(HTMLDialogElement.prototype, FakeDialog);

// The entrance names the user for the pages below it. A test that shows a page without the
// entrance and names no user gets this one.
vi.mock("./live/session", async (original) => {
  const { use } = await import("react");
  const session = await original<typeof import("./live/session")>();
  const reader = { id: "reader", name: "Reader", administrator: true };
  return { ...session, useUser: () => use(session.UserContext) ?? reader };
});
