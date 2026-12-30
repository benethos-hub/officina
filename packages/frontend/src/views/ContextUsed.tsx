import type { Agent } from "../api/types";
import { Meter } from "../blocks/Meter";
import { sayContext } from "./answers";
import "./compact.css";

interface Props {
  agent: Agent;
  /** In a line with other words. The sentence on the limit is left out. */
  inLine?: boolean;
}

/**
 * How full the context of an agent is, or nothing before its first answer. The bar ends
 * where its history is compacted. An agent that is never compacted has words alone.
 */
export function ContextUsed({ agent, inLine = false }: Props) {
  const { context_tokens: used, context_window: window, compacts_at: limit } = agent;
  if (used == null) return null;
  if (limit == null) return <>{sayContext(agent)}</>;
  const sizes = `${used.toLocaleString()} of ${limit.toLocaleString()} tokens`;
  if (inLine) {
    return (
      <Meter label="Used of the context" used={used} most={limit} calm>
        {sizes} until its history is compacted
      </Meter>
    );
  }
  return (
    <div className="contextused">
      <Meter label="Used of the context" used={used} most={limit} calm>
        {sizes}
      </Meter>
      <p className="hint">
        At {limit.toLocaleString()} tokens its history is compacted.
        {window != null && ` The model could take ${window.toLocaleString()}.`}
      </p>
    </div>
  );
}
