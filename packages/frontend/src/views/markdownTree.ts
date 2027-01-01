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

/** The tree of a text, or null when the library fails at it. */
export function treeOf(text: string): MarkdownTree | null {
  try {
    return markdown.runSync(markdown.parse(text));
  } catch {
    // The library calls itself for each list inside of another one. At some number it fails.
    return null;
  }
}
