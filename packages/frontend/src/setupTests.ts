// What every test needs that the stand-in for a browser does not have.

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
