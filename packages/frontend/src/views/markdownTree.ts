// What a text in Markdown says, as a tree of elements that a page can show.

import remarkGfm from "remark-gfm";
import remarkParse from "remark-parse";
import remarkRehype from "remark-rehype";
import { unified } from "unified";

const markdown = unified()
  .use(remarkParse)
  .use(remarkGfm)
  .use(remarkRehype, {
    // HTML is a text like any other.
    handlers: { html: (_, { value }: { value: string }) => ({ type: "text", value }) },
  });

export type MarkdownTree = ReturnType<typeof markdown.runSync>;

/**
 * How many elements may stand around a part. The documents of this repository have fewer
 * than ten. Chrome ended the whole page between 1,400 and 1,600.
 */
const DEEPEST = 100;

/**
 * How many parts a tree may have. Of the trees that were tried below it, the slowest held
 * Chrome for 0.6 seconds. A table can have far more parts. Each of its rows gets as many
 * cells as the first one, so 4,000 characters can become a million.
 */
const MOST = 200_000;

/** The tree of a text, or null when there is none that a page can show. */
export function treeOf(text: string): MarkdownTree | null {
  try {
    const tree = markdown.runSync(markdown.parse(text));
    return canBeShown(tree) ? tree : null;
  } catch {
    // The library calls itself for each list inside of another one. At some number it fails.
    return null;
  }
}

function canBeShown(tree: MarkdownTree): boolean {
  let level = tree.children;
  let parts = 0;
  for (let around = 0; level.length > 0; around++) {
    parts += level.length;
    if (around > DEEPEST || parts > MOST) return false;
    level = level.flatMap((one) => (one.type === "element" ? one.children : []));
  }
  return true;
}
