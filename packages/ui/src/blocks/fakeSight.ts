// A stand-in for what tells a page that a part of it came into sight, for the tests.

export class FakeSight {
  /** Whether a part is in sight as soon as it is there. A test can switch that off. */
  static open = true;
  static all: FakeSight[] = [];

  /** Let everything come into sight that is watched. */
  static see() {
    for (const one of [...FakeSight.all]) one.saw([{ isIntersecting: true }]);
  }

  readonly saw: (seen: { isIntersecting: boolean }[]) => void;

  constructor(saw: (seen: { isIntersecting: boolean }[]) => void) {
    this.saw = saw;
    FakeSight.all.push(this);
  }

  observe() {
    this.saw([{ isIntersecting: FakeSight.open }]);
  }

  disconnect() {
    FakeSight.all = FakeSight.all.filter((one) => one !== this);
  }
}
