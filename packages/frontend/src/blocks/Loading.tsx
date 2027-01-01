interface Props {
  /** The server does not have the request for the list. */
  unknown: boolean;
  /** What stands there while the list loads. Nothing for a list that shows no word then. */
  children?: string | false | null;
}

/**
 * What stands in the place of a list that is not there. A list that cannot be loaded says
 * so. A page meets that when it stayed open over an update of the server, and loading it
 * anew brings the page that fits.
 */
export function Loading({ unknown, children }: Props) {
  if (unknown) {
    return (
      <p className="none" role="alert">
        This could not be loaded. Load the page again.
      </p>
    );
  }
  if (children === undefined || children === null || children === false) return null;
  return <p className="none">{children}</p>;
}
