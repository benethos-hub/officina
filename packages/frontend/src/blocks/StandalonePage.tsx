import type { ReactNode } from "react";

import { useTabName } from "./tabTitle";
import "./card.css";
import "./standalonepage.css";

interface Props {
  /** The sign and the name of the product, as the bar shows them. */
  icon: string;
  name: string;
  title: string;
  /** A sentence below the title that says what the page is for. */
  lead?: ReactNode;
  children: ReactNode;
}

/**
 * A page that stands alone: one card in the middle and no bar. A person who is not
 * signed in sees such a page, since the bar leads to pages that they cannot open.
 */
export function StandalonePage({ icon, name, title, lead, children }: Props) {
  useTabName(title);
  return (
    <main className="standalone">
      <section className="card" aria-label={title}>
        <p className="product">
          <img src={icon} alt="" />
          <b>{name}</b>
        </p>
        <h1>{title}</h1>
        {lead !== undefined && <p className="lead">{lead}</p>}
        {children}
      </section>
    </main>
  );
}
