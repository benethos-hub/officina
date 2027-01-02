import { useEffect, useId, useRef, useState } from "react";
import type {
  InputHTMLAttributes,
  ReactNode,
  RefObject,
  SubmitEvent,
  TextareaHTMLAttributes,
} from "react";

import { Button } from "./Button";
import { useOwnFocus } from "./ownFocus";
import "./field.css";
import "./form.css";

interface FormProps {
  /** What the form is for, for a screen reader. */
  label: string;
  /** Called when a person sends the form and every field is valid. */
  send: () => void;
  /** No person opened the form. It is a part of its page and takes no focus. */
  alwaysThere?: boolean;
  children: ReactNode;
}

/**
 * A form in a card. Each field stands under its name. The first one has the focus
 * when a person opens the form.
 */
export function Form({ label, send, alwaysThere = false, children }: FormProps) {
  const own = useOwnFocus<HTMLFormElement>(!alwaysThere);
  useAlertInSight(own);

  function submit(submitted: SubmitEvent) {
    submitted.preventDefault();
    send();
  }

  return (
    <form
      ref={own}
      className="fields"
      aria-label={label}
      tabIndex={alwaysThere ? undefined : -1}
      onSubmit={submit}
    >
      {children}
    </form>
  );
}

/** Bring into sight what the form says of a refusal. It can stand below the window. */
function useAlertInSight(form: RefObject<HTMLFormElement | null>) {
  const last = useRef<Element | null>(null);
  useEffect(() => {
    const alert = form.current?.querySelector("[role=alert]") ?? null;
    if (alert !== last.current) alert?.scrollIntoView({ block: "nearest" });
    last.current = alert;
  });
}

interface Named {
  label: string;
  /** A line below the field that says what it is for. */
  hint?: ReactNode;
  value: string;
  change: (value: string) => void;
}

type Without<Props> = Omit<Props, "id" | "value" | "onChange" | "className">;

interface InputProps extends Named, Without<InputHTMLAttributes<HTMLInputElement>> {
  /** The field is for a few characters, as a name. */
  short?: boolean;
}

/** A field for one line. */
export function Input({ label, hint, value, change, short = false, ...rest }: InputProps) {
  const id = useId();
  return (
    <>
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        className={short ? "field short" : "field"}
        aria-describedby={hint === undefined ? undefined : `${id}-hint`}
        value={value}
        onChange={(changed) => {
          change(changed.target.value);
        }}
        {...rest}
      />
      <Hint id={id} hint={hint} />
    </>
  );
}

type WithoutKind<Props> = Omit<Without<Props>, "type" | "autoComplete">;

interface PasswordProps extends Named, WithoutKind<InputHTMLAttributes<HTMLInputElement>> {
  /**
   * The one that a person has, or one that they set. A browser offers the kept one
   * for the first and a made-up one for the second.
   */
  which: "current" | "new";
}

/** A field for a password. A person can look at what they wrote. */
export function Password({ label, hint, value, change, which, ...rest }: PasswordProps) {
  const id = useId();
  const [shown, setShown] = useState(false);
  return (
    <>
      <label htmlFor={id}>{label}</label>
      <span className="withshow">
        <input
          id={id}
          className="field"
          type={shown ? "text" : "password"}
          autoComplete={`${which}-password`}
          // Nothing corrects a password or makes its first letter large.
          autoCapitalize="off"
          spellCheck={false}
          aria-describedby={hint === undefined ? undefined : `${id}-hint`}
          value={value}
          onChange={(changed) => {
            change(changed.target.value);
          }}
          {...rest}
        />
        <Button
          small
          aria-label={`${shown ? "Hide" : "Show"}: ${label}`}
          onClick={() => {
            setShown(!shown);
          }}
        >
          {shown ? "Hide" : "Show"}
        </Button>
      </span>
      <Hint id={id} hint={hint} />
    </>
  );
}

interface AreaProps extends Named, Without<TextareaHTMLAttributes<HTMLTextAreaElement>> {
  /** The end of the text is in sight at first, since something new stands there. */
  atEnd?: boolean;
}

/** A field for several lines. */
export function Area({ label, hint, value, change, atEnd = false, ...rest }: AreaProps) {
  const id = useId();
  return (
    <>
      <label htmlFor={id}>{label}</label>
      <textarea
        ref={atEnd ? goToEnd : undefined}
        id={id}
        className="field"
        aria-describedby={hint === undefined ? undefined : `${id}-hint`}
        value={value}
        onChange={(changed) => {
          change(changed.target.value);
        }}
        {...rest}
      />
      <Hint id={id} hint={hint} />
    </>
  );
}

function goToEnd(field: HTMLTextAreaElement | null) {
  if (field === null) return;
  field.setSelectionRange(field.value.length, field.value.length);
  field.scrollTop = field.scrollHeight;
}

/** Each choice as its value and its words. */
type Options = (readonly [value: string, words: string])[];

interface SelectProps extends Named {
  choices: Options;
  /** More choices, below a name for each group of them. An empty group is left out. */
  groups?: { label: string; choices: Options }[];
  /** The form is not sent while the choice with an empty value is picked. */
  required?: boolean;
}

/** A choice of one among a few. */
export function Select(props: SelectProps) {
  const { label, hint, value, change, choices, groups, required = false } = props;
  const id = useId();
  return (
    <>
      <label htmlFor={id}>{label}</label>
      <select
        id={id}
        className="field"
        aria-describedby={hint === undefined ? undefined : `${id}-hint`}
        value={value}
        required={required}
        onChange={(changed) => {
          change(changed.target.value);
        }}
      >
        <Options of={choices} />
        {groups?.map(
          (group) =>
            group.choices.length > 0 && (
              <optgroup key={group.label} label={group.label}>
                <Options of={group.choices} />
              </optgroup>
            ),
        )}
      </select>
      <Hint id={id} hint={hint} />
    </>
  );
}

function Options({ of }: { of: Options }) {
  return of.map(([choice, words]) => (
    <option key={choice} value={choice}>
      {words}
    </option>
  ));
}

interface GroupProps {
  /** What the fields are together, as the first link of a list. */
  label: string;
  /** What can be done with the group, beside its name. */
  tools?: ReactNode;
  children: ReactNode;
}

/** Fields of a form that belong together, under a name of their own. */
export function Group({ label, tools, children }: GroupProps) {
  return (
    <fieldset className="group">
      <legend>{label}</legend>
      {tools !== undefined && <div className="grouptools">{tools}</div>}
      {children}
    </fieldset>
  );
}

interface FilePickProps {
  label: string;
  /** A line below the field that says what it is for. */
  hint?: ReactNode;
  /** Called with the file that a person picked, or with null when none is picked. */
  pick: (file: File | null) => void;
}

/** A field that takes one file from the machine of a person. */
export function FilePick({ label, hint, pick }: FilePickProps) {
  const id = useId();
  return (
    <>
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        type="file"
        className="filepick"
        aria-describedby={hint === undefined ? undefined : `${id}-hint`}
        onChange={(changed) => {
          pick(changed.target.files?.[0] ?? null);
        }}
      />
      <Hint id={id} hint={hint} />
    </>
  );
}

interface CheckProps {
  label: string;
  /** A line below it that says what it is for. */
  hint?: ReactNode;
  checked: boolean;
  change: (checked: boolean) => void;
  disabled?: boolean;
}

/** A box to tick, with its words beside it. */
export function Check({ label, hint, checked, change, disabled = false }: CheckProps) {
  const id = useId();
  return (
    <>
      <label className="checkrow">
        <input
          type="checkbox"
          aria-describedby={hint === undefined ? undefined : `${id}-hint`}
          checked={checked}
          disabled={disabled}
          onChange={(changed) => {
            change(changed.target.checked);
          }}
        />
        {label}
      </label>
      <Hint id={id} hint={hint} ofBox />
    </>
  );
}

interface HintProps {
  id: string;
  hint: ReactNode;
  /** It stands below the words of a box, and not below the box. */
  ofBox?: boolean;
}

function Hint({ id, hint, ofBox = false }: HintProps) {
  if (hint === undefined) return null;
  return (
    <p id={`${id}-hint`} className={ofBox ? "hint ofbox" : "hint"}>
      {hint}
    </p>
  );
}
