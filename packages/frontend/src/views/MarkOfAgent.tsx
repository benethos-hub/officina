import type { Point } from "../api/types";
import { Fact, Facts } from "../blocks/Card";
import { Fold } from "../blocks/Fold";
import { HistoryMark } from "../blocks/HistoryMark";
import type { AgentCompacted, Kept } from "../live/compaction";
import { Formatted } from "./Formatted";
import { showHidden } from "./hidden";
import { usePersons } from "./persons";
import { shortOf } from "./short";
import { Cut } from "./TextOfRun";
import { Time } from "./Time";
import "./compact.css";
import "./turn.css";

interface Props {
  mark: AgentCompacted;
  /** The agent whose history it is, as the page names it. */
  name: string;
  /** The size of its context behind the mark. Unknown until its next answer. */
  after: number | undefined;
  /** What stays word for word, found among the events before the mark. */
  kept: Kept;
  /** The points of the run, by their numbers. */
  points: Map<number, Point>;
}

/** Who or what began a compaction, as the closed mark says it. */
const BEGAN: Partial<Record<string, string>> = {
  limit: " by itself, at its size limit",
  person: ", as a person asked",
  too_large: " by itself, after a request was too large",
} satisfies Record<AgentCompacted["data"]["asked_by"], string>;

/** Who or what began a compaction, in words that follow what is said of it. */
export function beganBy(mark: AgentCompacted): string {
  // A later worker can name a cause that this page does not know.
  return BEGAN[mark.data.asked_by] ?? "";
}

/** The mark of a compaction: what the agent goes on with, and how that came about. */
export function MarkOfAgent({ mark, name, after, kept, points }: Props) {
  const { data } = mark;
  const before = data.context_tokens;
  return (
    <HistoryMark
      title={`${name} compacted its history${beganBy(mark)}`}
      about={
        <>
          {after === undefined
            ? `from ${say(before)} tokens`
            : `from ${say(before)} to ${say(after)} tokens`}
          , <Time value={mark.time} />
        </>
      }
    >
      <Why mark={mark} kept={kept} />
      <div className="summary">
        <h3>What the agent goes on with</h3>
        <Formatted text={showHidden(data.summary.text)} />
        {data.summary.cut && <Cut />}
      </div>
      <WordForWord mark={mark} kept={kept} />
      {data.points.length > 0 && (
        <Fold summary={count(data.points.length, "point", "points") + " of its memory"}>
          <p className="hint">The agent is told of them again behind the summary.</p>
          <ul className="keptpoints">
            {data.points.map((number) => (
              <li key={number}>
                <b>{points.get(number)?.kind ?? "point"}</b>
                {shortOf(points.get(number)?.text ?? `Point ${String(number)}`)}
              </li>
            ))}
          </ul>
        </Fold>
      )}
      {data.skills.length > 0 && (
        <p className="hint">
          It had loaded {data.skills.length === 1 ? "the skill" : "the skills"}{" "}
          {data.skills.join(", ")}. Their instructions are not taken over. It loads a skill
          again when it needs it.
        </p>
      )}
      <Facts>
        <Fact name="Before">{say(before)} tokens</Fact>
        <Fact name="After">
          {after === undefined ? "The next answer says it." : `${say(after)} tokens`}
        </Fact>
        <Fact name="Cost">
          {count(data.requests, "request", "requests")}, {say(data.input_tokens)} tokens in,{" "}
          {say(data.output_tokens)} out
          <p className="hint">
            {say(data.cache_read_tokens)} of the tokens in came from the cache.
          </p>
        </Fact>
      </Facts>
    </HistoryMark>
  );
}

/** The place of a mark on the page, so that a link can lead there. */
export function markId(position: number): string {
  return `mark-${String(position)}`;
}

const STAYS = "What stands above is still here, but the agent does not see it any more.";

/** Why the history was compacted. */
function Why({ mark, kept }: Pick<Props, "mark" | "kept">) {
  const { asked_by: cause, keep } = mark.data;
  // A later worker can name a cause that this page does not know.
  const by: string = cause;
  if (by === "person") {
    return (
      <div>
        <p className="hint">
          A person asked for it{keep !== null && " and said what to keep"}. {STAYS}
        </p>
        {keep !== null && <p className="quoted">{showHidden(keep)}</p>}
        <LeftOut kept={kept} />
      </div>
    );
  }
  if (by === "limit") {
    return (
      <div>
        <p className="hint">
          Its context had reached the size at which the history of this agent is compacted.{" "}
          {STAYS}
        </p>
        <LeftOut kept={kept} />
        <FromEarlierWish keep={keep} />
      </div>
    );
  }
  if (by === "too_large") {
    return (
      <div>
        <p className="hint">
          The provider refused a request as too large. {STAYS}
          {kept.leftOut.length > 0 &&
            " The newest results made it so, and the summary was written without them. The" +
              " agent can ask for them again:"}
        </p>
        <Without leftOut={kept.leftOut} />
        <FromEarlierWish keep={keep} />
      </div>
    );
  }
  return (
    <div>
      <p className="hint">{STAYS}</p>
      <LeftOut kept={kept} />
      <Wish said="A person said what to keep. That held for this summary:" keep={keep} />
    </div>
  );
}

/** The results that a summary was written without, whatever began the compaction. */
function LeftOut({ kept }: Pick<Props, "kept">) {
  if (kept.leftOut.length === 0) return null;
  return (
    <>
      <p className="hint">
        The summary was written without these results. The agent can ask for them again:
      </p>
      <Without leftOut={kept.leftOut} />
    </>
  );
}

/** Such results, each named by its tool. */
function Without({ leftOut }: { leftOut: Kept["leftOut"] }) {
  if (leftOut.length === 0) return null;
  return (
    <ul className="without">
      {leftOut.map(({ id, tool }) => (
        <li key={id}>
          <code className="branch">{tool ?? id}</code>
        </li>
      ))}
    </ul>
  );
}

/**
 * What a person asked to keep at an earlier compaction. The words hold for every later
 * summary of the agent, until a wish without words takes them away.
 */
function FromEarlierWish({ keep }: { keep: string | null }) {
  const said =
    "A person said at an earlier compaction what to keep. That held for this summary too:";
  return <Wish said={said} keep={keep} />;
}

/** The words of a wish that held for a summary, behind a sentence about them. */
function Wish({ said, keep }: { said: string; keep: string | null }) {
  if (keep === null) return null;
  return (
    <>
      <p className="hint">{said}</p>
      <p className="quoted">{showHidden(keep)}</p>
    </>
  );
}

/** What stays word for word beside the instructions and the task. */
function WordForWord({ mark, kept }: Pick<Props, "mark" | "kept">) {
  const { first } = usePersons();
  const { messages, answers } = mark.data;
  return (
    <Fold summary={sayKept(messages.length, answers.length)}>
      <p className="hint">
        Its instructions and its task stand in front of the summary as they were.
        {messages.length + answers.length > 0 && " So does this:"}
      </p>
      {kept.messages.map((one) => (
        <div key={one.position} className="kept">
          <p className="quoted">{showHidden(one.text.text)}</p>
          <small>
            {first(one.by)} wrote it, <Time value={one.time} />
          </small>
        </div>
      ))}
      {kept.answers.map((one) => (
        <div key={one.position} className="kept">
          <p className="quoted">{showHidden(one.question ?? "A question to the level above")}</p>
          <small>The agent asked the level above and got this answer:</small>
          <p className="quoted">{showHidden(one.answer?.text ?? "")}</p>
        </div>
      ))}
      {kept.messages.length + kept.answers.length < messages.length + answers.length && (
        <p className="hint">The page does not hold all of them. The timeline above does.</p>
      )}
    </Fold>
  );
}

function sayKept(messages: number, answers: number): string {
  const more = [
    ...(messages > 0 ? [`${count(messages, "message", "messages")} of a person`] : []),
    ...(answers > 0 ? [`${count(answers, "answer", "answers")} from the level above`] : []),
  ];
  if (more.length === 0) return "Its instructions and its task, word for word";
  return `Its instructions, its task and ${more.join(" and ")}, word for word`;
}

function count(number: number, one: string, many: string): string {
  return `${say(number)} ${number === 1 ? one : many}`;
}

function say(number: number): string {
  return number.toLocaleString();
}
