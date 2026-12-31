import { useLayoutEffect, useRef } from "react";
import type { ClipboardEvent, KeyboardEvent, ReactNode, SubmitEvent } from "react";

import { Button, IconButton } from "./Button";
import { useDroppedFiles } from "./droppedFiles";
import { FileAtField, FilesAtField, whyHeld } from "./FileAtField";
import type { HeldFile } from "./FileAtField";
import "./textfield.css";

/** The files that go along with a text, and what a person does with them. */
export interface FilesOfField {
  held: HeldFile[];
  add: (files: File[]) => void;
  remove: (id: string) => void;
  /** Why no file can go along here. Left out where files can. */
  none?: string;
}

interface Props {
  /** What the field is for, for a screen reader. */
  label: string;
  /** The words in the empty field. */
  placeholder?: string;
  text: string;
  change: (text: string) => void;
  /** Send the text. Called only when there is one and nothing is under way. */
  send: () => void;
  /** The words of the button that sends. */
  button: string;
  /** A request is under way. */
  sending?: boolean;
  /** The most characters that the server takes. */
  most: number;
  /** What follows the words on the keys, below the field. */
  hint?: ReactNode;
  /** Why the text cannot be sent now. It stays in the field. */
  barred?: string | undefined;
  /** Why the last text was not taken. */
  failed?: string | null;
  /** Further buttons, before the one that sends. */
  children?: ReactNode;
  /** Inside a card: no frame of its own, no button for files and no words on the keys. */
  inCard?: boolean;
  /** Files go along with the text. Left out, the button for files says that none can. */
  files?: FilesOfField;
}

/**
 * The field for a text that is sent: a task, a message, an answer.
 *
 * Enter sends. Shift and Enter begin a new line. The field grows with its text.
 *
 * A file comes with the plus, by pasting it or by dropping it anywhere on the page. The
 * text waits until each file is at the server.
 */
export function TextField(props: Props) {
  const { label, placeholder, text, change, send, button, most, hint, children } = props;
  const { sending = false, barred, failed = null, inCard = false, files } = props;
  const field = useRef<HTMLTextAreaElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  const takes = files !== undefined && files.none === undefined;
  const dropping = useDroppedFiles(takes ? files.add : undefined, files !== undefined);
  const held = barred ?? (files === undefined ? null : whyHeld(files.held));
  const can = !sending && held === null && text.trim() !== "";

  useLayoutEffect(() => {
    const { current } = field;
    if (current === null) return;
    // The height of the text is known only once the field is free to shrink.
    current.style.height = "auto";
    // Inside a card the field has a frame, which is no part of its text.
    const frame = current.offsetHeight - current.clientHeight;
    current.style.height = `${String(current.scrollHeight + frame)}px`;
  }, [text]);

  function submit(submitted: SubmitEvent) {
    submitted.preventDefault();
    if (can) send();
  }

  function onKey(pressed: KeyboardEvent<HTMLTextAreaElement>) {
    // Enter can end a word that a person composes from several keys.
    if (pressed.key !== "Enter" || pressed.shiftKey || pressed.nativeEvent.isComposing) {
      return;
    }
    pressed.preventDefault();
    if (can) send();
  }

  function onPaste(pasted: ClipboardEvent) {
    // A table program puts a text and a picture of it there. The text counts.
    if (!takes || pasted.clipboardData.types.includes("text/plain")) return;
    const given = [...pasted.clipboardData.files];
    if (given.length === 0) return;
    pasted.preventDefault();
    files.add(given);
  }

  const box = files === undefined ? "writebox" : "writebox withfiles";
  return (
    <form className={inCard ? "write incard" : "write"} onSubmit={submit}>
      <div className={dropping ? `${box} dropping` : box}>
        {dropping && (
          <p className="drophere">{files?.none ?? "Let go to add the files to your text."}</p>
        )}
        {files !== undefined && files.held.length > 0 && (
          <FilesAtField label="Files that go with the text">
            {files.held.map((file) => (
              <FileAtField
                key={file.id}
                file={file}
                remove={() => {
                  files.remove(file.id);
                }}
              />
            ))}
          </FilesAtField>
        )}
        {!inCard && files === undefined && (
          <IconButton icon="plus" label="Add a file. Not available yet." disabled />
        )}
        {files !== undefined && (
          <>
            <IconButton
              icon="plus"
              label={files.none ?? "Add files"}
              disabled={!takes}
              onClick={() => {
                picker.current?.click();
              }}
            />
            <input
              ref={picker}
              type="file"
              aria-label="Files to add"
              multiple
              hidden
              onChange={(changed) => {
                files.add([...(changed.target.files ?? [])]);
                // The same file can be picked again after it was taken away.
                changed.target.value = "";
              }}
            />
          </>
        )}
        <textarea
          ref={field}
          rows={1}
          aria-label={label}
          placeholder={placeholder}
          maxLength={most}
          value={text}
          onChange={(changed) => {
            change(changed.target.value);
          }}
          onKeyDown={onKey}
          onPaste={onPaste}
        />
        {children}
        <Button look="main" type="submit" disabled={!can}>
          {button}
        </Button>
      </div>
      {held !== null && (
        <p className="hint" role="status">
          {held}
        </p>
      )}
      {!inCard && held === null && (
        <p className="hint">
          Enter sends. Shift and Enter begin a new line.{hint !== undefined && " "}
          {hint}
        </p>
      )}
      {failed !== null && <p role="alert">{failed}</p>}
    </form>
  );
}
