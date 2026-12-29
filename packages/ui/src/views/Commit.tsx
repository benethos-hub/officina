/** A commit by the first characters of its name. */
export function Commit({ name }: { name: string }) {
  return (
    <code className="branch" title={name}>
      {name.slice(0, 7)}
    </code>
  );
}
