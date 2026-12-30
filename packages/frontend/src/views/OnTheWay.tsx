import type { Agent } from "../api/types";
import "./turn.css";

/** The messages of persons that an agent did not take yet. */
export function OnTheWay({ messages }: { messages: Agent["messages"] }) {
  if (messages.length === 0) return null;
  return (
    <ul className="ontheway" aria-label="On the way">
      {messages.map((message) => (
        <li key={message.id}>
          <span className="hint">On the way</span>
          <p className="quoted">{message.text}</p>
        </li>
      ))}
    </ul>
  );
}
