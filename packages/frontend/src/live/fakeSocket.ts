// A stand-in for the WebSocket of the browser, for the tests.

import { vi } from "vitest";

export class FakeSocket {
  static all: FakeSocket[] = [];

  static get last(): FakeSocket {
    const last = FakeSocket.all.at(-1);
    if (last === undefined) throw new Error("No WebSocket was opened.");
    return last;
  }

  /** The newest one to an address that ends in this way. */
  static to(path: string): FakeSocket {
    const found = FakeSocket.all.findLast((one) => one.url.endsWith(path));
    if (found === undefined) throw new Error(`No WebSocket was opened to ${path}.`);
    return found;
  }

  /** The newest connection that follows a run, wherever it begins. */
  static ofRun(id: string): FakeSocket {
    const found = FakeSocket.all.findLast((one) =>
      one.url.includes(`/api/live/runs/${id}?after=`),
    );
    if (found === undefined) throw new Error(`No WebSocket follows the run ${id}.`);
    return found;
  }

  onopen: (() => void) | null = null;
  onmessage: ((message: { data: string }) => void) | null = null;
  onclose: ((closed: { code: number }) => void) | null = null;
  closed = false;
  readonly url: string;

  constructor(url: string) {
    this.url = url;
    FakeSocket.all.push(this);
  }

  close() {
    this.end(1000);
  }

  /** The connection ends, from whichever side. */
  end(code: number) {
    if (this.closed) return;
    this.closed = true;
    this.onclose?.({ code });
  }

  send(data: unknown) {
    this.onmessage?.({ data: JSON.stringify(data) });
  }
}

export function installFakeSocket() {
  FakeSocket.all = [];
  vi.stubGlobal("WebSocket", FakeSocket);
}
