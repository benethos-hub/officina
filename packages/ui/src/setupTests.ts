// What every test needs that the stand-in for a browser does not have.

import { FakeGrowth } from "./blocks/fakeGrowth";

// A history watches its own growth. No test has to say so.
Object.assign(globalThis, { ResizeObserver: FakeGrowth });
