// A WebSocket to the server that is joined again after it was lost.

export interface Handlers {
  /** The connection stands. A promise that fails counts as a lost connection. */
  opened: (signal: AbortSignal) => Promise<void> | void;
  message: (data: unknown) => void;
  lost: () => void;
  /** The server ended the connection for good, with one of its own codes. */
  refused?: (code: number) => void;
}

const FIRST_WAIT = 500;
const LONGEST_WAIT = 10_000;
// The codes from 4000 on are chosen by the server of Officina.
const OWN_CODES = 4000;

/**
 * Connect and stay connected until the returned function is called.
 *
 * `path` is asked before each attempt, so that it can name the last known
 * position.
 */
export function connect(path: () => string, handlers: Handlers): () => void {
  let wait = FIRST_WAIT;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let socket: WebSocket | undefined;
  let attempt = new AbortController();
  let ended = false;

  function join() {
    const current = new WebSocket(address(path()));
    socket = current;
    attempt = new AbortController();
    const { signal } = attempt;

    current.onopen = () => {
      Promise.resolve(handlers.opened(signal)).then(
        () => {
          wait = FIRST_WAIT;
        },
        () => {
          current.close();
        },
      );
    };
    current.onmessage = (message: MessageEvent<string>) => {
      handlers.message(JSON.parse(message.data));
    };
    current.onclose = (closed) => {
      attempt.abort();
      if (ended) return;
      if (closed.code >= OWN_CODES) {
        handlers.refused?.(closed.code);
        return;
      }
      handlers.lost();
      timer = setTimeout(join, wait);
      wait = Math.min(wait * 2, LONGEST_WAIT);
    };
  }

  join();
  return () => {
    ended = true;
    clearTimeout(timer);
    attempt.abort();
    socket?.close();
  };
}

function address(path: string): string {
  const url = new URL(path, window.location.href);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  return url.href;
}
