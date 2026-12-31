import type { RunOfThread } from "../api/types";
import { Said } from "../blocks/History";
import { HistoryMark } from "../blocks/HistoryMark";
import { Link } from "../blocks/Link";
import { LongText } from "../blocks/LongText";
import { runAddress } from "./address";
import { FilesOfText } from "./FilesOfText";
import { Formatted } from "./Formatted";
import { usePersons } from "./persons";
import { Progress } from "./Progress";
import { StopRun } from "./StopRun";
import { withLines } from "./TextOfRun";
import { Time } from "./Time";
import { RunHead, TooLate, WhyFailed } from "./Turn";
import "./turn.css";

interface Props {
  run: RunOfThread;
  /** Put a text into the field. */
  offer: (text: string) => void;
}

/** One text of a person in a chat and what the agent answered. */
export function ChatTurn({ run, offer }: Props) {
  const { first, isOther } = usePersons();
  const writer = run.entered_by_user;
  const byOther = isOther(writer);
  return (
    <article className="turn" aria-label={`Run ${String(run.place)}`}>
      <Said
        side={byOther ? "theirs" : "mine"}
        who={
          <>
            {byOther ? first(writer) : "You"}, <Time value={run.opened_at} />
          </>
        }
      >
        <LongText text={run.task} whole={withLines("The whole text", run.task)} />
      </Said>
      <FilesOfText files={run.attachments ?? []} />
      <div className="card pad outcome">
        <RunHead run={run} asks={false} />
        {run.answer !== null && (
          <div className="answer">
            <Formatted text={run.answer} />
          </div>
        )}
        {run.failure !== null && <WhyFailed failure={run.failure} />}
        {run.messages_not_taken.map((message, index) => (
          <TooLate key={index} message={message} offer={offer} />
        ))}
        {/* A text that is sent meanwhile is the next run, so none goes to the agent. */}
        {run.state === "running" && <Progress runId={run.id} projectId={null} takesMessages={false} />}
        {/* A person waits for the answer here, so the way to stop it is here too. */}
        {run.state === "running" && (
          <p className="meta">
            <StopRun runId={run.id} small />
          </p>
        )}
      </div>
    </article>
  );
}

/**
 * The mark where the older part of a talk was summed up. The page keeps what stands
 * above it. The agent gets the summary in its place.
 */
export function Folded({ run }: { run: RunOfThread }) {
  return (
    <HistoryMark
      title="The agent knows what stands above from a summary"
      about={<Time value={run.opened_at} />}
    >
      <Formatted text={run.conversation ?? ""} />
      <p className="meta">
        <Link href={runAddress(run.id)}>The run that wrote it</Link>
      </p>
    </HistoryMark>
  );
}
