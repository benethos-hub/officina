import { useLayoutEffect, useRef } from "react";
import type { KeyboardEvent, ReactNode, SubmitEvent } from "react";

import { Button, IconButton } from "./Button";
import "./textfield.css";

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
  /** Why the last text was not taken. */
  failed?: string | null;
  /** Further buttons, before the one that sends. */
  children?: ReactNode;
  /** Inside a card: no frame of its own, no button for files and no words on the keys. */
  inCard?: boolean;
}

/**
 * The field for a text that is sent: a task, a message, an answer.
 *
 * Enter sends. Shift and Enter begin a new line. The field grows with its text.
 */
export function TextField(props: Props) {
  const { label, placeholder, text, change, send, button, most, hint, children } = props;
  const { sending = false, failed = null, inCard = false } = props;
  const field = useRef<HTMLTextAreaElement>(null);
  const can = !sending && text.trim() !== "";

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

  return (
    <form className={inCard ? "write incard" : "write"} onSubmit={submit}>
      <div className="writebox">
        {!inCard && (
          <IconButton icon="plus" label="Add a file. This comes in a later step." disabled />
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
        />
        {children}
        <Button look="main" type="submit" disabled={!can}>
          {button}
        </Button>
      </div>
      {!inCard && (
        <p className="hint">
          Enter sends. Shift and Enter begin a new line.{hint !== undefined && " "}
          {hint}
        </p>
      )}
      {failed !== null && <p role="alert">{failed}</p>}
    </form>
  );
}
