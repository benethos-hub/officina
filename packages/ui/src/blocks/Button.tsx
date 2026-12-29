import type { ButtonHTMLAttributes, ReactNode } from "react";

import { Icon } from "./Icon";
import type { IconName } from "./Icon";
import "./button.css";

interface Props extends ButtonHTMLAttributes<HTMLButtonElement> {
  /** `main` is the one that a place is for. `risk` ends or removes something. */
  look?: "main" | "risk";
  /** For a button inside a card or a row. */
  small?: boolean;
}

/** A button. It has a frame, and the main one of a place is filled. */
export function Button({ look, small = false, type = "button", ...rest }: Props) {
  const names = ["btn", look, small ? "small" : undefined];
  return <button type={type} className={names.filter(Boolean).join(" ")} {...rest} />;
}

/** Buttons side by side, as below a question. */
export function Buttons({ children }: { children: ReactNode }) {
  return <div className="buttons">{children}</div>;
}

interface IconProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  icon: IconName;
  /** What it does. A sign alone says nothing to a screen reader. */
  label: string;
}

/** A button that shows a sign alone. */
export function IconButton({ icon, label, type = "button", ...rest }: IconProps) {
  return (
    <button type={type} className="plain" aria-label={label} title={label} {...rest}>
      <Icon name={icon} />
    </button>
  );
}
