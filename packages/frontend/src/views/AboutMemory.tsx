import type { Project } from "../api/types";
import { Fold } from "../blocks/Fold";
import { Link } from "../blocks/Link";
import { canChangeMemory } from "../live/memory";
import { useMay } from "./access";
import { instructionsAddress } from "./address";
import { IN_MEMORY, KINDS } from "./kinds";
import "./memory.css";

interface Props {
  project: Project;
  /** The memory holds nothing yet. All of the explanation is open then. */
  empty: boolean;
}

/** What the memory is for. The rest is folded, for a person who wants to know more. */
export function AboutMemory({ project, empty }: Props) {
  const byPerson = project.memory === "manual";
  const mayChange = useMay("own");
  const person = mayChange ? "you" : "a person";
  return (
    <div className="aboutmemory">
      <p>
        The memory holds what this project has learned, so that no thread begins from nothing.
        The agents mark what would cost the next one time.{" "}
        {byPerson ? `${mayChange ? "You take" : "A person takes"} in` : "The coordinator takes in"}{" "}
        what helps later work.
        {mayChange && canChangeMemory(project) && " You can change all of it."}
      </p>
      {empty && (
        <p className="nothing">
          This project has learned nothing yet. When a thread comes to rest,{" "}
          {byPerson
            ? `what its agents marked waits for ${person} here.`
            : "the coordinator looks at what its agents marked."}
          {mayChange && canChangeMemory(project) && " You can also write the first entry yourself."}
        </p>
      )}
      <Fold summary="How the memory works" open={empty}>
        <h3>How something gets here</h3>
        <ol>
          <li>
            While an agent works, it marks a <b>point</b>: something that was decided, a trap,
            how a thing is. It says why and names what the point rests on.
          </li>
          <li>
            When the agent is done, the agent above it takes in the points that matter. At the
            end of a run they go to its thread.
          </li>
          <li>
            {byPerson
              ? `When the thread comes to rest, ${mayChange ? "you take" : "a person takes"} a point into the memory or ${mayChange ? "leave" : "leaves"} it out.`
              : `Once the thread is at rest, the coordinator takes a point into the memory or leaves it out with its next run, and says why. When it is unsure, it asks ${person} and goes on.`}{" "}
            A point that was taken in is an <b>entry</b>.
            {mayChange && " You can take every decision back."}
          </li>
        </ol>
        <h3>What the words in front mean</h3>
        <dl className="meanings">
          {IN_MEMORY.map((kind) => (
            <div key={kind}>
              <dt>{KINDS[kind].name}</dt>
              <dd>{KINDS[kind].means}</dd>
            </div>
          ))}
        </dl>
        <h3>Who reads it</h3>
        <dl className="meanings">
          <div>
            <dt>All of it</dt>
            <dd>the coordinator, the dispatcher and every type that is not named below</dd>
          </div>
          <div>
            <dt>None of it</dt>
            <dd>
              the reader, the researcher, the part-reviewer, the web-researcher and the adviser.
              The first three see what the agent above them holds. What an agent knows that asks
              the web could leave with its question.
            </dd>
          </div>
        </dl>
        <p>
          These are the types that come with the system. The file of a type says how far it
          reads.
        </p>
        <h3>What it is not</h3>
        <p>
          An entry informs the agents. What they have to do stands in the{" "}
          <Link href={instructionsAddress(project.id)}>instructions of the project</Link>.
        </p>
      </Fold>
    </div>
  );
}
