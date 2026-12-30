import type { ReactNode } from "react";

import "./meter.css";

interface Props {
  /** What is measured, for a screen reader. */
  label: string;
  used: number;
  most: number;
  /** Nothing is wrong when it is full. So the bar keeps its colour. */
  calm?: boolean;
  /** The words beside the bar, as "612 of 4,000 characters". */
  children: ReactNode;
}

/** From this share on the bar says that the end is near. */
const NEAR = 0.8;

/** A short bar that says how much of a limit is used. */
export function Meter({ label, used, most, calm = false, children }: Props) {
  const share = most === 0 ? 1 : used / most;
  const near = share >= 1 ? "meter full" : share >= NEAR ? "meter near" : "meter";
  const look = calm ? "meter" : near;
  return (
    <span className="measured">
      <span
        className={look}
        role="meter"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={most}
        aria-valuenow={Math.min(used, most)}
      >
        <span style={{ width: `${String(Math.min(1, share) * 100)}%` }} />
      </span>
      <small>{children}</small>
    </span>
  );
}
