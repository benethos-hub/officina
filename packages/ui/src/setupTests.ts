// What every test needs that the stand-in for a browser does not have.

import { FakeGrowth } from "./blocks/fakeGrowth";

// A history watches its own growth. No test has to say so.
Object.assign(globalThis, { ResizeObserver: FakeGrowth });
// Nothing has a place there, so nothing comes into sight.
Object.assign(Element.prototype, { scrollIntoView: () => undefined });
