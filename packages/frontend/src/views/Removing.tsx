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
  /** The words of the button that leaves all as it is. */
  stay?: string;
  small?: boolean;
}

/** The question before something goes. It opens below the button that asks for it. */
export function Removing(props: Props) {
  const { question, button, remove, keep, stay = "Keep it", small = false } = props;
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
          {stay}
        </Button>
      </Buttons>
      {failed !== null && <p role="alert">{failed}</p>}
    </div>
  );
}
