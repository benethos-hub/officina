import { useEffect, useRef, useState } from "react";
import type { CSSProperties, ReactNode } from "react";

import { Icon } from "./Icon";
import type { IconName } from "./Icon";
import "./item.css";
import "./menu.css";

/** A button narrower than this shows a sign alone. Its menu opens beside it. */
const NARROW = 120;
const GAP = 4;
const WIDTH_BESIDE = 250;
/** What stays free between the menu and the edge of the window. */
const EDGE = 12;

/**
 * Say where the menu stands. It takes its place from the window, not from the part
 * around its button. That part can scroll and would cut the menu off.
 */
function placeOf(button: HTMLElement, upwards: boolean): CSSProperties {
  const at = button.getBoundingClientRect();
  const beside = at.width < NARROW;
  const left = beside ? at.right + 2 * GAP : at.left;
  const width = beside ? WIDTH_BESIDE : at.width;
  if (upwards) {
    const bottom = window.innerHeight - (beside ? at.bottom : at.top - GAP);
    return { left, width, bottom, maxHeight: window.innerHeight - bottom - EDGE };
  }
  const top = beside ? at.top : at.bottom + GAP;
  return { left, width, top, maxHeight: window.innerHeight - top - EDGE };
}

interface Props {
  /** What the menu is for. It is the title of the button. */
  label: string;
  /** What the button shows. */
  button: ReactNode;
  /** Open towards the top, as at the foot of the bar. */
  upwards?: boolean;
  children: ReactNode;
}

/**
 * A button that opens a list of entries.
 *
 * The list closes on a click on an entry, a click elsewhere and the key Escape. It
 * also closes when the focus goes on to something behind it.
 */
export function Menu({ label, button, upwards = false, children }: Props) {
  const [place, setPlace] = useState<CSSProperties | null>(null);
  const whole = useRef<HTMLDivElement>(null);
  const opener = useRef<HTMLButtonElement>(null);
  const isOpen = place !== null;

  useEffect(() => {
    if (!isOpen) return;
    function close() {
      setPlace(null);
    }
    function onPress(pressed: MouseEvent) {
      const inside = pressed.target instanceof Node && whole.current?.contains(pressed.target);
      if (inside !== true) close();
    }
    function onKey(pressed: KeyboardEvent) {
      if (pressed.key !== "Escape") return;
      close();
      opener.current?.focus();
    }
    document.addEventListener("mousedown", onPress);
    document.addEventListener("keydown", onKey);
    // The place was taken from the window as it was.
    window.addEventListener("resize", close);
    return () => {
      document.removeEventListener("mousedown", onPress);
      document.removeEventListener("keydown", onKey);
      window.removeEventListener("resize", close);
    };
  }, [isOpen]);

  return (
    <div
      className="menu"
      ref={whole}
      onBlur={({ relatedTarget }) => {
        // Not every browser says where a click takes the focus. The press closes then.
        const isElsewhere = relatedTarget !== null && !whole.current?.contains(relatedTarget);
        if (isElsewhere) setPlace(null);
      }}
    >
      <button
        ref={opener}
        type="button"
        className="menubutton"
        aria-expanded={isOpen}
        title={label}
        onClick={() => {
          const { current } = opener;
          setPlace(isOpen || current === null ? null : placeOf(current, upwards));
        }}
      >
        {button}
      </button>
      {place !== null && (
        // The entries take the click. The list only hears of it, to close.
        <div
          className="menulist"
          role="group"
          aria-label={label}
          style={place}
          onClick={(clicked) => {
            const on = clicked.target instanceof Element ? clicked.target : null;
            if (on?.closest("a, button") == null) return;
            setPlace(null);
            // The entry had the focus and is gone with the list.
            opener.current?.focus();
          }}
        >
          {children}
        </div>
      )}
    </div>
  );
}

interface ItemProps {
  icon?: IconName;
  /** Where it leads. Without an address the entry is a button. */
  href?: string;
  /** What a button does. */
  act?: () => void;
  /** It is the one that is picked, as the project that is open. */
  current?: boolean;
  /** It does nothing yet. These words at its end say so, as "not available yet". */
  later?: string;
  /** A mark at its end, as a dot for what waits. */
  mark?: ReactNode;
  children: ReactNode;
}

/** One entry of a menu. */
export function MenuItem(props: ItemProps) {
  const { icon, href, act, current = false, later, mark, children } = props;
  const inner = (
    <>
      {icon !== undefined && <Icon name={icon} />}
      <span className="label">{children}</span>
      {mark}
      {later !== undefined && <span className="tag">{later}</span>}
    </>
  );
  if (href !== undefined) {
    return (
      <a className="item" href={href} aria-current={current ? "true" : undefined}>
        {inner}
      </a>
    );
  }
  return (
    <button
      type="button"
      className="item"
      aria-pressed={current ? "true" : undefined}
      disabled={later !== undefined}
      onClick={act}
    >
      {inner}
    </button>
  );
}

/** A line between two groups of entries. */
export function MenuLine() {
  return <hr />;
}
