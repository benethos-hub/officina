// Formats long texts beside the page, in workers of the browser.

import type { MarkdownTree } from "./markdownTree";

/** How many texts are formatted at the same time. The others wait for their turn. */
const AT_ONCE = 4;

/**
 * How long one text may take, in milliseconds. 200,000 characters of the documents of this
 * repository took 0.35 seconds at most, in Chrome, Edge and Firefox. The rest is room for a
 * slower machine.
 */
const LONGEST = 5_000;

interface Order {
  text: string;
  take: (tree: MarkdownTree | null) => void;
}

const waiting = new Set<Order>();
let free = AT_ONCE;

/**
 * Format a text and hand out its tree, or null when it has none. The function that this
 * gives is for a page that does not need the tree any more.
 */
export function formatBeside(text: string, take: Order["take"]): () => void {
  const order = { text, take };
  waiting.add(order);
  if (free > 0) void workOff();
  return () => {
    waiting.delete(order);
    order.take = () => undefined;
  };
}

/** Format one text after the other, until none waits. */
async function workOff() {
  free--;
  let beside: Worker | null = null;
  // A text that comes in meanwhile is part of it.
  for (const order of waiting) {
    waiting.delete(order);
    beside ??= begin();
    const tree = await treeFrom(beside, order.text);
    if (tree === undefined) {
      // Nothing else ends its work. The next text gets another worker.
      beside.terminate();
      beside = null;
    }
    order.take(tree ?? null);
  }
  beside?.terminate();
  free++;
}

function begin(): Worker {
  return new Worker(new URL("./markdownBeside.ts", import.meta.url), { type: "module" });
}

/** What a worker answers to a text. Undefined when it took too long or could not begin. */
function treeFrom(beside: Worker, text: string): Promise<MarkdownTree | null | undefined> {
  return new Promise((resolve) => {
    const end = (tree?: MarkdownTree | null) => {
      clearTimeout(timer);
      resolve(tree);
    };
    const timer = setTimeout(end, LONGEST);
    beside.onmessage = ({ data }: MessageEvent<MarkdownTree | null>) => {
      end(data);
    };
    beside.onerror = () => {
      end();
    };
    beside.postMessage(text);
  });
}
