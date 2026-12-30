import type { ReactNode } from "react";

import "./link.css";

interface Props {
  href: string;
  /** The browser saves what the link leads to and opens no page. */
  download?: boolean;
  children: ReactNode;
}

/** A link in a text or beside a title. It has the accent colour. */
export function Link({ href, download = false, children }: Props) {
  return (
    <a className="link" href={href} download={download}>
      {children}
    </a>
  );
}

/** A link to a page of somebody else. Its tab is a new one and knows nothing of this page. */
export function LinkOutside(props: { href: string; title: string; children: ReactNode }) {
  const { href, title, children } = props;
  return (
    <a className="link" href={href} title={title} target="_blank" rel="noopener noreferrer">
      {children}
    </a>
  );
}

/** A link that looks like a button, where a button would lead to a page. */
export function ButtonLink(props: { href: string; main?: boolean; children: ReactNode }) {
  const { href, main = false, children } = props;
  return (
    <a className={main ? "btn main" : "btn"} href={href}>
      {children}
    </a>
  );
}
