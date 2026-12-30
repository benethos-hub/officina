import { Fragment, useEffect, useRef } from "react";
import type { ReactNode, RefObject } from "react";

import { Count } from "./Chip";
import { Icon } from "./Icon";
import type { IconName } from "./Icon";
import { useTabName } from "./tabTitle";
import { takeWayOn } from "./wayOn";
import "./pagehead.css";

export interface Step {
  label: string;
  /** Missing for the page itself. */
  address?: string | undefined;
}

export interface Tab {
  label: string;
  address: string;
  icon: IconName;
  count?: number | undefined;
}

interface Props {
  /** The way to the page, from the first page on. */
  steps?: Step[];
  title: string;
  /** A line below the title. */
  lead?: ReactNode;
  /** The pages that stand side by side, as those of a project. */
  tabs?: Tab[];
  /** The address of the tab that is open. */
  open?: string;
  /** What the tab of the browser names, when it is not the title. */
  tabName?: string;
  /** The part whose waiting things the tab of the browser counts, as a project. */
  within?: string | null;
  /** The state of what the page shows, and its buttons. They stand on the right. */
  children?: ReactNode;
}

/**
 * The head of a page: the way to it, its title, its state and its buttons.
 *
 * It stays where it is while the part below it scrolls. It also names the page in
 * the tab of the browser. The title takes the focus when a person comes from another
 * page. So the Tab key begins with the page, and a screen reader says which one it is.
 */
export function PageHead(props: Props) {
  const { steps, title, lead, tabs, open, tabName, within = null, children } = props;
  const heading = useHeading();
  useTabName(tabName ?? title, within);
  return (
    <header className={tabs === undefined ? "pagehead flat" : "pagehead"}>
      {steps !== undefined && (
        <nav className="path" aria-label="Path">
          {steps.map(({ label, address }, index) => (
            <Fragment key={address ?? label}>
              {index > 0 && " / "}
              {address === undefined ? label : <a href={address}>{label}</a>}
            </Fragment>
          ))}
        </nav>
      )}
      <div className="headline">
        <div className="name">
          {/* The pages of a project have one title, so what is read aloud says more. */}
          <h1 ref={heading} tabIndex={-1} aria-label={tabName}>
            {title}
          </h1>
          {lead !== undefined && <p className="lead">{lead}</p>}
        </div>
        <div className="headend">{children}</div>
      </div>
      {tabs !== undefined && (
        <nav className="tabs" aria-label={`Pages of ${title}`}>
          {tabs.map(({ label, address, icon, count }) => (
            <a key={address} href={address} aria-current={address === open ? "page" : undefined}>
              <Icon name={icon} />
              {label}
              {count !== undefined && (
                <>
                  {" "}
                  <Count of={count} />
                </>
              )}
            </a>
          ))}
        </nav>
      )}
    </header>
  );
}

function useHeading(): RefObject<HTMLHeadingElement | null> {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (!takeWayOn()) return;
    // A form of the page can have it already. A page that loads for long can find a
    // person in another field.
    if (document.activeElement?.matches("input, select, textarea") === true) return;
    heading.current?.focus({ preventScroll: true });
  }, []);
  return heading;
}
