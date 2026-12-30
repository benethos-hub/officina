import { Count } from "./Chip";
import { Icon } from "./Icon";
import type { IconName } from "./Icon";
import "./tabs.css";

export interface Tab {
  label: string;
  address: string;
  icon: IconName;
  /** How many there are. Left out and at 0 nothing shows. */
  count?: number | undefined;
  /** How many things wait there for a person. The number has the colour for that. */
  waiting?: number | undefined;
  /** What a pointer reads on it. */
  title?: string | undefined;
}

interface Props {
  /** What the pages belong to, for a screen reader. */
  label: string;
  tabs: Tab[];
  /** The address of the tab that is open. */
  open?: string | undefined;
}

/** A row of pages that stand side by side, each with a sign and a word. */
export function Tabs({ label: ofAll, tabs, open }: Props) {
  return (
    <nav className="tabs" aria-label={ofAll}>
      {tabs.map(({ label, address, icon, count = 0, waiting = 0, title }) => (
        <a
          key={address}
          href={address}
          title={title}
          aria-current={address === open ? "page" : undefined}
        >
          <Icon name={icon} />
          {label}
          {count > 0 && (
            <>
              {" "}
              <Count of={count} />
            </>
          )}
          {waiting > 0 && (
            <>
              {" "}
              <Count of={waiting} look="wait" />
            </>
          )}
        </a>
      ))}
    </nav>
  );
}
