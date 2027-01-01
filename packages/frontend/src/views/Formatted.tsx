import { toJsxRuntime } from "hast-util-to-jsx-runtime";
import { memo, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { Fragment, jsx, jsxs } from "react/jsx-runtime";

import { Guard } from "../blocks/Guard";
import { LinkOutside } from "../blocks/Link";
import { formatBeside } from "./formatBeside";
import "./formatted.css";
import { showHidden } from "./hidden";
import { treeOf } from "./markdownTree";
import type { MarkdownTree } from "./markdownTree";

/**
 * Up to how many characters the page formats a text itself, so that it stands there at once.
 * Of the texts that were tried, the slowest held the page for 0.3 seconds.
 */
const SHORT = 2_000;

interface Props {
  text: string;
  /**
   * The text is that of a file. The lines of a paragraph flow on there, as Markdown has it.
   * In an answer each one stays a line.
   */
  ofFile?: boolean;
}

/**
 * A text of a model in Markdown.
 *
 * HTML in it is shown as text. The browser asks no address that the text names,
 * until a person follows a link. A text that cannot be formatted stands there as
 * it is.
 */
export const Formatted = memo(function Formatted({ text, ofFile = false }: Props) {
  const tree = useTree(text);
  const asItIs = <pre className={tree === undefined ? "meanwhile" : undefined}>{text}</pre>;
  return (
    <div className={ofFile ? "formatted offile" : "formatted"}>
      {tree ? (
        <Guard key={text} instead={asItIs}>
          <FromTree tree={tree} />
        </Guard>
      ) : (
        asItIs
      )}
    </div>
  );
});

/**
 * The tree of a text. Null means that it has none, and undefined that it is on its way.
 *
 * Some texts keep the library busy for minutes. So a longer one is formatted beside the page,
 * where the work on it can be ended.
 */
function useTree(text: string): MarkdownTree | null | undefined {
  const isShort = text.length <= SHORT;
  const [made, setMade] = useState<{ from: string; tree: MarkdownTree | null }>();
  useEffect(() => {
    if (isShort) return undefined;
    return formatBeside(text, (tree) => {
      setMade({ from: text, tree });
    });
  }, [isShort, text]);
  if (isShort) return treeOf(text);
  return made?.from === text ? made.tree : undefined;
}

function FromTree({ tree }: { tree: MarkdownTree }) {
  return toJsxRuntime(tree, { Fragment, jsx, jsxs, components: PARTS }) as ReactNode;
}

const PARTS = {
  // The page has the headings of the first two levels.
  h1: "h3",
  h2: "h4",
  h3: "h5",
  h4: "h6",
  h5: "h6",
  a({ href = "", children }: { href?: string; children?: ReactNode }) {
    if (!/^https?:\/\//i.test(href)) return <>{children}</>;
    return (
      // The address says where a link leads whose words say something else.
      <LinkOutside href={href} title={showHidden(href)}>
        {children}
      </LinkOutside>
    );
  },
  img({ src = "", alt = "" }: { src?: string; alt?: string }) {
    return <span>{`${alt === "" ? "Picture" : alt} (${showHidden(src)})`}</span>;
  },
};
