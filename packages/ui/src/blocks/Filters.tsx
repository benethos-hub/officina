import "./field.css";
import "./filters.css";

export interface Choice<Value extends string> {
  value: Value;
  label: string;
  /** How many rows it would show. */
  count?: number | undefined;
}

interface PicksProps<Value extends string> {
  /** What the choices are of, for a screen reader. */
  label: string;
  /** Show the label before the choices. A row with several groups needs it. */
  named?: boolean;
  choices: Choice<Value>[];
  /** Null when nothing is picked. */
  picked: Value | null;
  pick: (value: Value) => void;
  /** Without it one choice is always picked. With it a click lets go of the picked one. */
  letGo?: () => void;
}

/** Choices of which one is picked: the filters of a list. */
export function Picks<Value extends string>(props: PicksProps<Value>) {
  const { label, named = false, choices, picked, pick, letGo } = props;
  return (
    <div className="picks" role="group" aria-label={label}>
      {named && <small>{label}</small>}
      {choices.map(({ value, label: words, count }) => (
        <button
          key={value}
          type="button"
          className="pill"
          aria-pressed={value === picked}
          onClick={() => {
            if (value === picked && letGo !== undefined) letGo();
            else pick(value);
          }}
        >
          <Counted words={words} count={count} />
        </button>
      ))}
    </div>
  );
}

interface PartsProps {
  /** What the parts are of, for a screen reader. */
  label: string;
  parts: { label: string; address: string; count?: number | undefined }[];
  /** The address of the part that shows. */
  open: string;
}

/**
 * The parts of a page of which one shows. They stand where the filters stand and look like
 * them. Each has an address of its own, so they are links.
 */
export function Parts({ label: ofAll, parts, open }: PartsProps) {
  return (
    <nav className="picks" aria-label={ofAll}>
      {parts.map(({ label, address, count }) => (
        <a
          key={address}
          className="pill"
          href={address}
          aria-current={address === open ? "page" : undefined}
        >
          <Counted words={label} count={count} />
        </a>
      ))}
    </nav>
  );
}

/** The words of a choice, and behind them how many rows it would show. */
function Counted({ words, count }: { words: string; count: number | undefined }) {
  if (count === undefined) return words;
  return (
    <>
      {words} <span>{count}</span>
    </>
  );
}

interface PickFromProps<Value extends string> {
  /** What the choices are of, for a screen reader. */
  label: string;
  choices: Choice<Value>[];
  picked: Value;
  pick: (value: Value) => void;
}

/** A filter with many choices. It takes the room of one, at the end of the filters. */
export function PickFrom<Value extends string>(props: PickFromProps<Value>) {
  const { label, choices, picked, pick } = props;
  return (
    <select
      className="field small pickfrom"
      aria-label={label}
      value={picked}
      onChange={(changed) => {
        const choice = choices.find((one) => one.value === changed.target.value);
        if (choice !== undefined) pick(choice.value);
      }}
    >
      {choices.map(({ value, label: words, count }) => (
        <option key={value} value={value}>
          {count === undefined ? words : `${words} (${String(count)})`}
        </option>
      ))}
    </select>
  );
}

interface SearchProps {
  /** What it finds, as "Find a thread". It is the words in the empty field too. */
  label: string;
  words: string;
  change: (words: string) => void;
}

/** The most characters of a search. The server refuses a longer one. */
const MOST = 200;

/** The field that narrows a list by words. */
export function SearchField({ label, words, change }: SearchProps) {
  return (
    <input
      type="search"
      className="field small"
      aria-label={label}
      placeholder={label}
      maxLength={MOST}
      value={words}
      onChange={(changed) => {
        change(changed.target.value);
      }}
    />
  );
}

/** Say whether a text holds each word of a search field. Case and order do not count. */
export function holds(text: string, words: string): boolean {
  const whole = text.toLowerCase();
  return words
    .toLowerCase()
    .split(/\s+/)
    .every((word) => whole.includes(word));
}
