import { AgentState } from "./AgentState";
import { Connection } from "./Connection";
import { EventView } from "./EventView";
import { pairResults, useTimeline } from "./events";

/** Shows one run as a timeline that grows while the agent works. */
export function RunView({ runId }: { runId: string }) {
  const { events, agents, connected, unknown } = useTimeline(runId);
  const results = pairResults(events);
  // A result is shown with its call.
  const paired = new Set([...results.values()].map((event) => event.position));
  const lastPosition = events.at(-1)?.position;

  return (
    <section>
      <p>
        <a href="#/">All runs</a>
      </p>
      <h2>Run {runId}</h2>
      {unknown ? (
        <p role="alert">The server knows no run with this id.</p>
      ) : (
        <Connection connected={connected} known={events.length > 0} />
      )}
      <ul className="agents">
        {agents.map((agent) => (
          <AgentState key={agent.id} agent={agent} />
        ))}
      </ul>
      <ol className="timeline">
        {events
          .filter((event) => !paired.has(event.position))
          .map((event) => (
            <EventView
              key={event.position}
              event={event}
              result={results.get(event.position)}
              last={event.position === lastPosition}
            />
          ))}
      </ol>
    </section>
  );
}
