import type { ReactNode } from "react";

import { IconButton } from "./Button";
import { Count } from "./Chip";
import { Icon } from "./Icon";
import type { IconName } from "./Icon";
import "./bar.css";
import "./item.css";

/** The bar at the side. A narrow one shows signs alone. */
export function Bar({ narrow, children }: { narrow: boolean; children: ReactNode }) {
  return <aside className={narrow ? "side narrow" : "side"}>{children}</aside>;
}

interface HeadProps {
  /** The address of the picture. */
  icon: string;
  name: string;
  /** Where the picture leads. */
  home: string;
  narrow: boolean;
  /** Make the bar narrow, or wide again. */
  flip: () => void;
}

/** The top of the bar: the picture, the name and the button for its width. */
export function BarHead({ icon, name, home, narrow, flip }: HeadProps) {
  return (
    <div className="brand">
      <a href={home} title="Overview">
        <img src={icon} alt="" />
      </a>
      <b>{name}</b>
      <span className="grow" />
      <IconButton
        icon="bar"
        label={narrow ? "Make the bar wide" : "Make the bar narrow"}
        onClick={flip}
      />
    </div>
  );
}

/** The way to the search over everything. It names the keys that open it too. */
export function BarSearch({ keys, open }: { keys: string; open: () => void }) {
  return (
    <button type="button" className="barsearch" title="Search" onClick={open}>
      <Icon name="search" />
      <span className="label">Search</span>
      <kbd>{keys}</kbd>
    </button>
  );
}

/** The part of the bar with the pages. It scrolls when the window is low. */
export function BarNav({ label, children }: { label: string; children: ReactNode }) {
  return (
    <nav className="nav" aria-label={label}>
      {children}
    </nav>
  );
}

interface SectionProps {
  title: string;
  /** A small button at the title, as for a new one. */
  tools?: ReactNode;
  children: ReactNode;
}

/** A group of entries under a title. A line stands between two groups. */
export function BarSection({ title, tools, children }: SectionProps) {
  return (
    <section className="barpart" aria-label={title}>
      <h3>
        {title}
        {tools}
      </h3>
      {children}
    </section>
  );
}

interface EntryProps {
  icon: IconName;
  href: string;
  label: string;
  /** What a pointer reads on it. The label when left out. */
  title?: string;
  /** The page it leads to is open. */
  current?: boolean;
  /** How many there are. Left out and at 0 nothing shows. */
  count?: number;
  /** The colour of the count. */
  look?: "wait" | "run";
}

/** One entry of the bar. It leads to a page. */
export function BarEntry(props: EntryProps) {
  const { icon, href, label, title, current = false, count = 0, look } = props;
  return (
    <a
      className="item"
      href={href}
      title={title ?? label}
      aria-current={current ? "page" : undefined}
    >
      <Icon name={icon} />
      <span className="label">{label}</span>
      {count > 0 && (
        <>
          {" "}
          <Count of={count} look={look} />
        </>
      )}
    </a>
  );
}

interface ListedProps {
  href: string;
  label: string;
  /** The page it leads to is open. */
  current?: boolean;
}

/**
 * One of many under a title, such as a chat. It has no sign and stands a little in.
 * A narrow bar leaves it out, since it has room for a sign alone.
 */
export function BarListed({ href, label, current = false }: ListedProps) {
  return (
    <a
      className="item listed"
      href={href}
      title={label}
      aria-current={current ? "page" : undefined}
    >
      <span className="label">{label}</span>
    </a>
  );
}

/**
 * The way to all of them, below the ones that the bar lists. A narrow bar shows it
 * with its sign, in place of the list.
 */
export function BarAll({ icon, href, label, current = false }: ListedProps & { icon: IconName }) {
  return (
    <a
      className="item listed all"
      href={href}
      title={label}
      aria-current={current ? "page" : undefined}
    >
      <Icon name={icon} />
      <span className="label">{label}</span>
    </a>
  );
}

/** A line at the foot of the bar that says how something stands. */
export function BarState({ look, children }: { look: "ok" | "bad"; children: string }) {
  return (
    <div className="state" role="status" title={children}>
      <span className={`dot ${look}`} />
      <span>{children}</span>
    </div>
  );
}
