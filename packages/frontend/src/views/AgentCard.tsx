import type { Agent } from "../api/types";
import { Fact, Facts } from "../blocks/Card";
import type { AgentCompacted } from "../live/compaction";
import { sayTokens } from "./answers";
import { AskToCompact } from "./AskToCompact";
import { ContextUsed } from "./ContextUsed";
import { markId } from "./MarkOfAgent";
import { Paused } from "./Paused";
import "./compact.css";

const MEANING: Record<Agent["state"], string> = {
  ready: "waits for a worker",
  working: "is working",
  waiting: "waits for a result",
  paused: "is paused",
  finished: "has finished",
  failed: "has failed",
  stopped: "was stopped",
};

interface Props {
  agent: Agent;
  name: string;
  /** The marks in its history, the oldest first. */
  marks: AgentCompacted[];
  /** Its history is compacted in this moment. */
  compacts: boolean;
  /** A person can tell it what a summary has to keep. */
  takesWords?: boolean;
  /** Called when a person begins to ask the agent for something. The card stays with it. */
  stay: () => void;
}

/** What there is to know about one agent of a run. */
export function AgentCard(props: Props) {
  const { agent, name, marks, compacts, takesWords = true, stay } = props;
  return (
    <section aria-label={`The agent ${name}`}>
      <h2>{name}</h2>
      <Paused agent={agent} name={name} />
      <Facts>
        <Fact name="State">{compacts ? "compacts its history" : meaningOf(agent)}</Fact>
        <Fact name="Model">{agent.model}</Fact>
        <Fact name="Turn">{agent.turn}</Fact>
        <Fact name="Tokens">{sayTokens(agent)}</Fact>
        {agent.context_tokens != null && (
          <Fact name="Context" wide={agent.compacts_at != null}>
            <ContextUsed agent={agent} />
          </Fact>
        )}
        {marks.length > 0 && (
          <Fact name="Compacted" wide>
            <Marks marks={marks} />
          </Fact>
        )}
        {agent.working_copy !== null && (
          <Fact name="Works in">
            {agent.working_copy === "own"
              ? "a working copy of its own"
              : "the working copy of an agent above"}
          </Fact>
        )}
        {agent.branch !== null && (
          <Fact name="Branch" wide>
            <code className="branch">{agent.branch}</code>
          </Fact>
        )}
      </Facts>
      <AskToCompact
        agent={agent}
        name={name}
        under={compacts}
        takesWords={takesWords}
        stay={stay}
      />
    </section>
  );
}

/** The marks of an agent, each as a way to its place in the timeline. */
function Marks({ marks }: { marks: AgentCompacted[] }) {
  return (
    <>
      {marks.length === 1 ? "once, at " : `${String(marks.length)} times, at `}
      {marks.map((mark, index) => (
        <span key={mark.position}>
          {index > 0 && (index === marks.length - 1 ? " and " : ", ")}
          <button
            type="button"
            className="link jump"
            onClick={() => {
              const place = document.getElementById(markId(mark.position));
              place?.scrollIntoView({ block: "center" });
              place?.querySelector("summary")?.focus({ preventScroll: true });
            }}
          >
            {new Date(mark.time).toLocaleTimeString()}
          </button>
        </span>
      ))}
    </>
  );
}

function meaningOf(agent: Agent): string {
  if (agent.commands.length > 0) return "waits for a verdict on a command";
  if (agent.state === "waiting" && agent.question !== null) {
    return "waits for an answer";
  }
  return MEANING[agent.state];
}
