import type { Agent } from "../api/types";
import { usePersons } from "./persons";
import "./turn.css";

/** The messages of persons that an agent did not take yet. */
export function OnTheWay({ messages }: { messages: Agent["messages"] }) {
  const { inside, isOther } = usePersons();
  if (messages.length === 0) return null;
  return (
    <ul className="ontheway" aria-label="On the way">
      {messages.map((message) => (
        <li key={message.id}>
          <span className="hint">
            On the way{isOther(message.by_user) && ` from ${inside(message.by_user)}`}
          </span>
          <p className="quoted">{message.text}</p>
        </li>
      ))}
    </ul>
  );
}
