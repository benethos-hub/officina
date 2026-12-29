import { useWaiting } from "../live/waiting";
import { WaitingEntry, nameOf } from "./WaitingEntry";

/** The questions and the commands of all runs that need a person. */
export function WaitingList() {
  const waiting = useWaiting();
  return (
    <section>
      <div className="head">
        <div className="grow">
          <h1>Waiting for you</h1>
          <p className="lead">
            Commands that the check is unsure about, and questions of the agents. The
            oldest come first.
          </p>
        </div>
      </div>
      {waiting === null && <p className="lead">The list is loading.</p>}
      {waiting?.length === 0 && <p className="lead">Nothing waits for you.</p>}
      {waiting?.map((one) => <WaitingEntry key={nameOf(one)} one={one} />)}
    </section>
  );
}
