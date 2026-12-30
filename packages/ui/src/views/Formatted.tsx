import Markdown from "react-markdown";
import type { Components } from "react-markdown";
import remarkGfm from "remark-gfm";

import { LinkOutside } from "../blocks/Link";
import "./formatted.css";
import { showHidden } from "./hidden";

/**
 * A text of a model in Markdown.
 *
 * HTML in it is shown as text. The browser asks no address that the text names,
 * until a person follows a link.
 */
export function Formatted({ text }: { text: string }) {
  return (
    <div className="formatted">
      <Markdown
        remarkPlugins={[remarkGfm]}
        // Every address stays as it is. The two parts below decide on it.
        urlTransform={(address) => address}
        components={PARTS}
      >
        {text}
      </Markdown>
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
