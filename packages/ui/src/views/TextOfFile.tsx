import { Formatted } from "./Formatted";

interface Props {
  /** The kind of the file. */
  kind: string;
  text: string;
}

/** The text of a file: formatted when it is Markdown, and any other one as it is. */
export function TextOfFile({ kind, text }: Props) {
  if (text.trim() === "") return <p className="none">The file is empty.</p>;
  return kind === "text/markdown" ? <Formatted text={text} ofFile /> : <pre>{text}</pre>;
}
