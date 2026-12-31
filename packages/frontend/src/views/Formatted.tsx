import Markdown from "react-markdown";
import type { Components } from "react-markdown";
import remarkGfm from "remark-gfm";

import { Guard } from "../blocks/Guard";
import { LinkOutside } from "../blocks/Link";
import "./formatted.css";
import { showHidden } from "./hidden";

interface Props {
  text: string;
  /**
   * The text is that of a file. The lines of a paragraph flow on there, as Markdown has it.
   * In an answer each one stays a line.
   */
  ofFile?: boolean;
}

/**
 * A line that opens more than 50 lists and quotations, one inside of the other.
 *
 * The library calls itself once for each of them. Many of them keep it busy for long,
 * and at some number it ends in an error.
 */
const TOO_DEEP = /^(?:[ \t]*(?:>|(?:[-*+]|\d{1,9}[.)])(?=[ \t]))){51}/m;

/**
 * More than 50 pictures and links, one inside of the other, or more than 500 stars or
 * underscores in a row. They keep the library busy for long too. A line that is drawn
 * with these signs is shorter, and brackets that nothing closes take no time.
 */
const TOO_DEEP_WITHIN = /(?:\[[^[\]]*){51}\]|\*{501}|_{501}/;

/**
 * A text of a model in Markdown.
 *
 * HTML in it is shown as text. The browser asks no address that the text names,
 * until a person follows a link. A text that the library cannot take stands there as
 * it is.
 */
export function Formatted({ text, ofFile = false }: Props) {
  const asItIs = <pre>{text}</pre>;
  return (
    <div className={ofFile ? "formatted offile" : "formatted"}>
      {TOO_DEEP.test(text) || TOO_DEEP_WITHIN.test(text) ? (
        asItIs
      ) : (
        <Guard key={text} instead={asItIs}>
          <Markdown
            remarkPlugins={[remarkGfm]}
            // Every address stays as it is. The two parts below decide on it.
            urlTransform={(address) => address}
            components={PARTS}
          >
            {text}
          </Markdown>
        </Guard>
      )}
    </div>
  );
}

const PARTS: Components = {
  // The page has the headings of the first two levels.
  h1: "h3",
  h2: "h4",
  h3: "h5",
  h4: "h6",
  h5: "h6",
  a({ href = "", children }) {
    if (!/^https?:\/\//i.test(href)) return <>{children}</>;
    return (
      // The address says where a link leads whose words say something else.
      <LinkOutside href={href} title={showHidden(href)}>
        {children}
      </LinkOutside>
    );
  },
  img({ src, alt = "" }) {
    const address = typeof src === "string" ? showHidden(src) : "";
    return <span>{`${alt === "" ? "Picture" : alt} (${address})`}</span>;
  },
};
