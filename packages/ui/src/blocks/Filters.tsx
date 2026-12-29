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
          {words}
          {count !== undefined && (
            <>
              {" "}
              <span>{count}</span>
            </>
          )}
        </button>
      ))}
    </div>
  );
}

interface SearchProps {
  /** What it finds, as "Find a thread". It is the words in the empty field too. */
  label: string;
  words: string;
  change: (words: string) => void;
}

/** The field that narrows a list by words. */
export function SearchField({ label, words, change }: SearchProps) {
  return (
    <input
      type="search"
      className="field small"
      aria-label={label}
      placeholder={label}
      value={words}
      onChange={(changed) => {
        change(changed.target.value);
      }}
    />
  );
}

/** Say whether a text holds the words of a search field. Case does not count. */
export function holds(text: string, words: string): boolean {
  return text.toLowerCase().includes(words.trim().toLowerCase());
}
