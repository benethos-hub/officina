import { IconButton } from "../blocks/Button";

/** The name of a branch, with a button that copies it. A name can be long. */
export function Branch({ name }: { name: string }) {
  return (
    <span className="copyable">
      <code className="branch">{name}</code>
      <IconButton
        icon="copy"
        label="Copy the name of the branch"
        onClick={() => {
          // A page that is not served over a safe connection has no clipboard.
          void (navigator.clipboard as Clipboard | undefined)?.writeText(name);
        }}
      />
    </span>
  );
}
