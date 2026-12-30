import { Button, Buttons } from "../blocks/Button";
import { useSending } from "./sending";
import "./removing.css";

interface Props {
  /** What goes, as a question, and what that means. */
  question: string;
  /** The words of the button that removes it. */
  button: string;
  remove: () => Promise<void>;
  /** It stays. */
  keep: () => void;
  small?: boolean;
}

/** The question before something goes. It opens below the button that asks for it. */
export function Removing({ question, button, remove, keep, small = false }: Props) {
  const { sending, failed, send } = useSending();
  return (
    <div className="asking">
      <p>{question}</p>
      <Buttons>
        <Button
          look="risk"
          small={small}
          disabled={sending}
          onClick={() => {
            void send(remove);
          }}
        >
          {button}
        </Button>
        <Button small={small} onClick={keep}>
          Keep it
        </Button>
      </Buttons>
      {failed !== null && <p role="alert">{failed}</p>}
    </div>
  );
}
