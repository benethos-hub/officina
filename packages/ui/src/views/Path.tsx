import { Fragment } from "react";

interface Step {
  label: string;
  /** Missing for the page itself. */
  address?: string | undefined;
}

/** Says where a page stands, with a way to each page above it. */
export function Path({ steps }: { steps: Step[] }) {
  return (
    <nav className="path" aria-label="Path">
      {steps.map(({ label, address }, index) => (
        <Fragment key={address ?? label}>
          {index > 0 && " / "}
          {address === undefined ? label : <a href={address}>{label}</a>}
        </Fragment>
      ))}
    </nav>
  );
}
