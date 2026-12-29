// A stand-in for what tells a page that a part of it grew, for the tests.

export class FakeGrowth {
  static all: FakeGrowth[] = [];

  /** Tell every part that is watched that it grew. */
  static grow() {
    for (const one of FakeGrowth.all) one.grew();
  }

  readonly grew: () => void;

  constructor(grew: () => void) {
    this.grew = grew;
    FakeGrowth.all.push(this);
  }

  observe() {
    this.grew();
  }

  disconnect() {
    FakeGrowth.all = FakeGrowth.all.filter((one) => one !== this);
  }
}
