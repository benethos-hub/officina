import type { ReactNode } from "react";

import { Button } from "./Button";
import "./fileatfield.css";

/** A file that waits at a field until its text is sent. */
export interface HeldFile {
  id: string;
  name: string;
  /** A few words about it, as its size. */
  about: string;
  /** The address of a small picture of it. Left out, the card shows its ending. */
  picture?: string;
  /** Whether it is at the server, on its way there, or why it is not taken. */
  stands: "there" | "sending" | { refused: string };
}

interface Props {
  file: HeldFile;
  /** Take the file away again. */
  remove: () => void;
}

/** A file at a field, as a small card. It says how the file stands and can be taken away. */
export function FileAtField({ file, remove }: Props) {
  const { name, stands } = file;
  const refused = typeof stands === "object" ? stands.refused : null;
  return (
    <li className={refused === null ? "fileatfield" : "fileatfield refused"}>
      {file.picture === undefined ? (
        <span className="ending" aria-hidden="true">
          {endingOf(name)}
        </span>
      ) : (
        <img src={file.picture} alt="" />
      )}
      <span className="what">
        <span title={name}>{name}</span>
        <small>
          {file.about}
          {stands === "sending" && ", on its way"}
          {refused !== null && `. ${refused}`}
        </small>
      </span>
      {stands === "sending" && <span className="moving" />}
      <Button small aria-label={`Take ${name} away`} title="Take it away" onClick={remove}>
        ×
      </Button>
    </li>
  );
}

function endingOf(name: string): string {
  const at = name.lastIndexOf(".");
  return at < 0 ? "?" : name.slice(at + 1, at + 5).toUpperCase();
}

/** The files at one field. */
export function FilesAtField({ label, children }: { label: string; children: ReactNode }) {
  return (
    <ul className="filesatfield" aria-label={label}>
      {children}
    </ul>
  );
}

/** Why a text cannot be sent yet because of its files, or null. */
export function whyHeld(files: HeldFile[]): string | null {
  const refused = files.filter((one) => typeof one.stands === "object");
  const [first] = refused;
  if (first !== undefined) {
    return refused.length === 1
      ? `${first.name} cannot go along. Take it away, then send.`
      : `${String(refused.length)} files cannot go along. Take them away, then send.`;
  }
  const sending = files.filter((one) => one.stands === "sending").length;
  if (sending === 0) return null;
  return sending === 1
    ? "One file is on its way to the server. The text can go when it is there."
    : `${String(sending)} files are on their way to the server. The text can go when they are there.`;
}
