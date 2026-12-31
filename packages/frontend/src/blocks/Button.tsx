import { useId } from "react";
import type { ButtonHTMLAttributes, ReactNode } from "react";

import { Icon } from "./Icon";
import type { IconName } from "./Icon";
import "./button.css";

interface Props extends ButtonHTMLAttributes<HTMLButtonElement> {
  /** `main` is the one that a place is for. `risk` ends or removes something. */
  look?: "main" | "risk";
  /** For a button inside a card or a row. */
  small?: boolean;
  /** A sign before the word. */
  icon?: IconName;
}

/** A button. It has a frame, and the main one of a place is filled. */
export function Button(props: Props) {
  const {
    look,
    small = false,
    icon,
    type = "button",
    children,
    ...rest
  } = props;
  const names = ["btn", look, small ? "small" : undefined, icon && "signed"];
  return (
    <button type={type} className={names.filter(Boolean).join(" ")} {...rest}>
      {icon !== undefined && <Icon name={icon} />}
      {children}
    </button>
  );
}

interface DownloadProps {
  href: string;
  /** What it downloads. A screen reader says it with the button. */
  what: string;
  /** The button of a page. It has the full size and names what it downloads itself. */
  named?: boolean;
}

/** A small button that downloads something. It is a link, and no page opens. */
export function DownloadButton({ href, what, named = false }: DownloadProps) {
  const words = `Download ${what}`;
  return (
    <a
      className={named ? "btn signed" : "btn small signed"}
      href={href}
      download
      aria-label={words}
    >
      <Icon name="download" />
      {named ? words : "Download"}
    </a>
  );
}

/** Buttons side by side, as below a question. */
export function Buttons({ children }: { children: ReactNode }) {
  return <div className="buttons">{children}</div>;
}

interface HintedProps extends Props {
  /** What follows from it. A screen reader says it with the button. */
  hint: ReactNode;
}

/** A button that says below it what follows, as where a person decides something. */
export function HintedButton({ hint, ...rest }: HintedProps) {
  const id = useId();
  return (
    <div className="hinted">
      <Button aria-describedby={id} {...rest} />
      <p id={id} className="hint">
        {hint}
      </p>
    </div>
  );
}

/** Such buttons side by side, where there is room. */
export function HintedButtons({ children }: { children: ReactNode }) {
  return <div className="hintedbuttons">{children}</div>;
}

interface IconProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  icon: IconName;
  /** What it does. A sign alone says nothing to a screen reader. */
  label: string;
}

/** A button that shows a sign alone. */
export function IconButton({
  icon,
  label,
  type = "button",
  ...rest
}: IconProps) {
  return (
    <button
      type={type}
      className="plain"
      aria-label={label}
      title={label}
      {...rest}
    >
      <Icon name={icon} />
    </button>
  );
}
