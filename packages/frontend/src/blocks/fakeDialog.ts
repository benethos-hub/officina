// A stand-in for the `dialog` element of the browser, for the tests. The one of jsdom
// cannot be shown.

const STOPS = "input, select, textarea, button, a[href], [tabindex]";
const before = new WeakMap<HTMLDialogElement, Element | null>();

/** What a browser gives a `dialog` as a window above the page. */
export const FakeDialog = {
  showModal(this: HTMLDialogElement) {
    if (this.open) throw new Error("The dialog is shown already.");
    before.set(this, document.activeElement);
    this.open = true;
    (this.querySelector<HTMLElement>(STOPS) ?? this).focus();
  },
  close(this: HTMLDialogElement) {
    if (!this.open) return;
    this.open = false;
    const had = before.get(this);
    if (had instanceof HTMLElement) had.focus();
    // A browser says it later, when what closed the window is through.
    queueMicrotask(() => this.dispatchEvent(new Event("close")));
  },
};
