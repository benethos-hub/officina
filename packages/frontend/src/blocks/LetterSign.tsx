import "./lettersign.css";

export type SignColour =
  | "blue"
  | "green"
  | "orange"
  | "red"
  | "violet"
  | "petrol"
  | "brown"
  | "grey";

interface Props {
  /** What stands on it, as DOCX. More than five letters are left out. */
  letters: string;
  colour: SignColour;
}

/** The most letters that fit on it. */
const MOST = 5;

/**
 * A coloured sheet with a few letters on it. It says nothing to a screen reader, so the
 * words beside it say what it stands for.
 */
export function LetterSign({ letters, colour }: Props) {
  const fits = letters.length <= MOST;
  return (
    <svg className={`lettersign ${colour}`} viewBox="0 0 40 48" aria-hidden="true">
      <path
        className="ground"
        d="M5 .5h20.5l14 14V43a4.5 4.5 0 0 1-4.5 4.5H5A4.5 4.5 0 0 1 .5 43V5A4.5 4.5 0 0 1 5 .5z"
      />
      <path className="corner" d="M25.5.5V10a4.5 4.5 0 0 0 4.5 4.5h9.5z" />
      {fits ? (
        <text x="20" y="36" className={letters.length > 4 ? "tight" : undefined}>
          {letters}
        </text>
      ) : (
        <path className="lines" d="M9 25h22M9 31h22M9 37h13" />
      )}
    </svg>
  );
}
