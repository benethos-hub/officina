import type { ReactNode } from "react";

import "./link.css";

/** A link in a text or beside a title. It has the accent colour. */
export function Link({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a className="link" href={href}>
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
