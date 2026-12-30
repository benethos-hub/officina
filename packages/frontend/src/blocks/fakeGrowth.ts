// A stand-in for what tells a page that a part of it grew, for the tests.

export class FakeGrowth {
  static all: FakeGrowth[] = [];

  /** Tell every part that is watched that it grew, or only those who watch this one. */
  static grow(part?: Element) {
    for (const one of FakeGrowth.all) {
      if (part === undefined || one.watched.includes(part)) one.grew();
    }
  }

  readonly grew: () => void;
  readonly watched: Element[] = [];

  constructor(grew: () => void) {
    this.grew = grew;
    FakeGrowth.all.push(this);
  }

  observe(part: Element) {
    this.watched.push(part);
    this.grew();
  }

  disconnect() {
    FakeGrowth.all = FakeGrowth.all.filter((one) => one !== this);
  }
}
