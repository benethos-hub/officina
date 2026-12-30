interface Props {
  connected: boolean;
  /** Something is shown already, which may be out of date. */
  known: boolean;
}

/** Says that the connection to the server is missing. */
export function Connection({ connected, known }: Props) {
  if (connected) return null;
  return (
    <p role="status" className="connection">
      {known
        ? "The connection to the server is lost. Trying again."
        : "Connecting to the server."}
    </p>
  );
}
