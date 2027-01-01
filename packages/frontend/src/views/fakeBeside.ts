// A stand-in for the worker of the browser that formats a text beside the page, for the tests.

type Answer = (event: { data: unknown }) => void;

export class FakeBeside {
  /** What it does with a text. A test can let it stay silent or fail. */
  static does: "answers" | "nothing" | "fails" = "answers";
  /** Those that were begun and not ended. */
  static all: FakeBeside[] = [];

  onmessage: Answer = () => undefined;
  onerror: () => void = () => undefined;
  /** The texts that it got. */
  readonly got: string[] = [];

  constructor() {
    FakeBeside.all.push(this);
  }

  postMessage(text: string) {
    this.got.push(text);
    // The answer comes later, as from a browser.
    if (FakeBeside.does === "answers") void this.answer(text);
    if (FakeBeside.does === "fails") {
      queueMicrotask(() => {
        this.onerror();
      });
    }
  }

  terminate() {
    FakeBeside.all = FakeBeside.all.filter((one) => one !== this);
  }

  private async answer(text: string) {
    // Most tests format no long text. They need not load the library.
    const { treeOf } = await import("./markdownTree");
    if (FakeBeside.all.includes(this)) this.onmessage({ data: treeOf(text) });
  }
}
