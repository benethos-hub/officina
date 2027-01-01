import { memo } from "react";
import type { ReactNode } from "react";

import type { NamedUser } from "../api/types";
import { Fold } from "../blocks/Fold";
import { LongText } from "../blocks/LongText";
import type { Entry, Purpose } from "../live/compaction";
import type { CommandChecked, SkillLoadEnded, ToolReturned } from "../live/events";
import { useAnswer } from "../live/signs";
import { sayAnswer, sayTokens } from "./answers";
import { Called } from "./Called";
import { Formatted } from "./Formatted";
import { showHidden } from "./hidden";
import { sayMemoryCall } from "./memoryCalls";
import type { Known } from "./ofPoints";
import { sayOutcome } from "./outcome";
import { usePersons } from "./persons";
import type { Persons } from "./persons";
import { Lacked, sayLoaded, saySkillCall } from "./skillCalls";
import { Block, Cut, Result, withLines } from "./TextOfRun";
import { Time } from "./Time";

interface Props {
  /** A mark is no entry. It stands across the timeline. */
  event: Entry;
  /** The name of its agent, when the run has several. */
  agent?: string | undefined;
  /** The result of a tool call, when it is there. */
  result?: ToolReturned | undefined;
  /** What the check said about the command of a tool call. */
  check?: CommandChecked | undefined;
  /** How it went when a tool call loaded a skill. */
  load?: SkillLoadEnded | undefined;
  /** Its agent did nothing since, so what this event began is still going on. */
  last: boolean;
  /** The text of this answer is the result of the agent. The event at its end has it. */
  isResult?: boolean;
  /** The memory of the run, for a call that has to do with it. */
  known?: Known | undefined;
  /** What the agent handed to the one above it at its end. */
  handed?: string | null;
  /** What a request is for when it belongs to a compaction, and the same for its answer. */
  purpose?: Purpose | undefined;
  /** The text of this answer is a summary that stands in a mark. */
  inMark?: boolean;
  /** The person who ended the pause before the agent went on. */
  endedBy?: NamedUser | undefined;
}

/** What an agent does with a request of a compaction. */
const COMPACTS: Record<Purpose, string> = {
  points: "First the agent marks in its memory what later work needs.",
  summary: "The agent writes the summary with which it goes on.",
  shorter_summary: "The summary was too long. The agent writes a shorter one.",
};

const ASKED_BY = {
  limit: "",
  person: " A person had asked for it.",
  too_large: " The provider had refused a request as too large.",
};

const THREAD_BRANCH = {
  moved: "points to it now.",
  beside: "was not moved. It holds something that this work does not.",
  in_use: "was not moved. It is checked out in the repository.",
} as const;

const WENT_ON = {
  worker_lost: "Another worker takes over after the last stored step.",
  worker_stopped:
    "Its worker was stopped. Another one goes on after the last stored step.",
  results: "The results it waited for have arrived.",
  pause_over: "Its pause is over. It goes on after the last stored step.",
};

const PAUSED = {
  provider_away: "The agent paused, since the provider of its model was away",
  money: "The agent paused, since the money for its model was used up",
  key: "The agent paused, since the key for its model was refused",
  model: "The agent paused, since its model was not known or its key may not use it",
};

const STAGE = { rules: "The rules", judge: "The judge" };

const VERDICT = {
  allow: "allowed the command",
  refuse: "refused the command",
  unsure: "is unsure about the command",
};

/**
 * Shows one event of a run. A long run has thousands of them. A new one draws only
 * itself and those that it changes.
 */
export const EventView = memo(function EventView(props: Props) {
  const { event, agent } = props;
  const { title, body } = describe(props, usePersons());
  return (
    <li className={`event ${event.kind}`}>
      <header>
        {agent !== undefined && <span className="who">{agent}</span>}{" "}
        <strong>{title}</strong> <Time value={event.time} />
      </header>
      {body}
    </li>
  );
});

function describe({
  event,
  result,
  check,
  load,
  last,
  isResult = false,
  known,
  handed = null,
  purpose,
  inMark = false,
  endedBy,
}: Props, persons: Persons): { title: string; body: ReactNode } {
  switch (event.kind) {
    case "agent_started": {
      const { task } = event.data;
      return {
        title: `Agent ${event.data.agent} started with the model ${event.data.model}`,
        body: (
          <>
            <div className="quoted">
              <LongText
                text={showHidden(task.text)}
                whole={withLines("The whole task", task.text)}
              />
            </div>
            {task.cut && <Cut />}
            {/* In the order in which the model reads them. An old event lacks some. */}
            {event.data.attachments != null && (
              <Fold summary="What it was told about the attachments">
                <Block text={event.data.attachments} />
              </Fold>
            )}
            {event.data.from_memory != null && (
              <Fold summary="What came with it from the memory">
                <Block text={event.data.from_memory} />
              </Fold>
            )}
            {event.data.record !== null && (
              <Fold summary="What it was told about earlier runs">
                <Block text={event.data.record} />
              </Fold>
            )}
          </>
        ),
      };
    }
    case "agent_went_on":
      return {
        title: "The agent goes on",
        body: (
          <p>
            {endedBy === undefined
              ? WENT_ON[event.data.reason]
              : `${persons.first(endedBy)} ended its pause. It goes on after the last stored step.`}
          </p>
        ),
      };
    case "model_requested":
      return {
        title:
          purpose === undefined
            ? `Request ${String(event.data.request)} to the model`
            : `Request ${String(event.data.request)} to the model, to compact the history`,
        body: (
          <>
            {purpose !== undefined && <p>{COMPACTS[purpose]}</p>}
            {last && <OnItsWay agentId={event.agent_id} />}
          </>
        ),
      };
    case "model_responded":
      return {
        title:
          purpose === undefined || purpose === "points"
            ? "The model answered"
            : "The model wrote the summary",
        body: (
          <>
            {isResult && <p>This is the result of the agent. It stands below.</p>}
            {inMark && <p>It stands in the mark below.</p>}
            {!isResult && !inMark && event.data.text.text !== "" && (
              <>
                <Formatted text={showHidden(event.data.text.text)} />
                {event.data.text.cut && <Cut />}
              </>
            )}
            {event.data.tools.length > 0 && (
              <p>
                Calls {event.data.tools.join(", ")}
                {event.data.tools_cut && " and more"}
              </p>
            )}
            <Tokens data={event.data} />
          </>
        ),
      };
    case "tool_called": {
      const said =
        result === undefined
          ? null
          : known === undefined
            ? saySkillCall(event, result, load)
            : sayMemoryCall(event, result, known);
      return said ?? {
        title: `Tool ${event.data.tool}`,
        body: (
          <>
            <Called call={event} />
            {check !== undefined && <Check event={check} />}
            {result?.by_user != null && <p>{persons.first(result.by_user)} answered.</p>}
            {result !== undefined && !isSaid(check, result) && <Result event={result} />}
            {result === undefined && last && (
              <p className="waiting">Waiting for the result.</p>
            )}
          </>
        ),
      };
    }
    case "tool_returned":
      return {
        title: `Result of the tool ${event.data.tool}`,
        body: <Result event={event} />,
      };
    case "command_checked":
      return {
        title: sayCheck(event, persons),
        body: <Reason event={event} />,
      };
    case "web_searched":
      return {
        title: "The agent searched the web",
        body: (
          <>
            <Block text={event.data.question} hidden />
            {event.data.queries.length > 0 && (
              <p>
                {`Searched for: ${event.data.queries.map(showHidden).join(", ")}`}
              </p>
            )}
            {event.data.pages.length === 0 ? (
              <p>No page was found.</p>
            ) : (
              <ul>
                {event.data.pages.map((page) => (
                  // An address from outside is shown, not linked.
                  <li key={page.address}>
                    {`${showHidden(page.title)} ${showHidden(page.address)}`}
                  </li>
                ))}
              </ul>
            )}
            <Tokens data={event.data} />
          </>
        ),
      };
    case "skill_load_ended":
      return {
        title: sayLoaded(event.data.skill, event.data.loaded),
        body: <Lacked load={event} />,
      };
    case "copy_kept":
      return {
        title: "The working copy could not be closed",
        body: (
          <>
            <p>
              The work stays on the machine of the worker, in the folder for working
              copies, under this name:
            </p>
            <pre>{event.data.folder}</pre>
          </>
        ),
      };
    case "branch_stored":
      return {
        title: `The work is stored in the branch ${event.data.branch}`,
        body: (
          <>
            <p>Commit {event.data.commit}</p>
            {event.data.thread !== null && (
              <p>
                {`${event.data.thread.branch} ${THREAD_BRANCH[event.data.thread.outcome]}`}
              </p>
            )}
          </>
        ),
      };
    case "branch_left":
      return {
        title: `The branch ${event.data.branch} from below is not merged into the work`,
        body: (
          <>
            <p>Commit {event.data.commit}</p>
            <p>
              {event.data.origin === null
                ? "The branch stays in the repository."
                : "The branch lies in the working copy of an agent above now."}
            </p>
          </>
        ),
      };
    case "branch_pushed":
      return {
        title: `The branch ${event.data.branch} was pushed to the remote`,
        body: <p>Commit {event.data.commit}</p>,
      };
    case "message_taken":
      return {
        title: `${persons.first(event.by_user)} wrote to the agent`,
        body: <Block text={event.data.text} />,
      };
    case "message_not_taken":
      return {
        title: `A message from ${persons.inside(event.by_user)} came too late`,
        body: <Block text={event.data.text} />,
      };
    case "compaction_failed":
      return {
        title: "The history of the agent could not be compacted",
        body: (
          <>
            <Block text={event.data.reason} />
            <p>
              The agent goes on with its whole history.{ASKED_BY[event.data.asked_by]}
              {event.data.next_at !== null &&
                ` It is tried again at ${event.data.next_at.toLocaleString()} tokens.`}
            </p>
          </>
        ),
      };
    case "compaction_not_done":
      return {
        title: "The agent ended before its history was compacted",
        body: (
          <>
            <p>
              A person had asked for it
              {event.data.keep !== null && " and had said what to keep"}.
            </p>
            {event.data.keep !== null && (
              <p className="quoted">{showHidden(event.data.keep)}</p>
            )}
          </>
        ),
      };
    case "agent_reminded":
      return {
        title: "The system reminded the agent before it ended",
        body: <Block text={event.data.text} />,
      };
    case "agent_waits":
      return {
        title: "The agent waits",
        body: (
          <>
            {(["result", "verdict"] as const).map((wanted) => {
              const calls = event.data.calls.filter((call) => call.waits_for === wanted);
              const tools = calls.map((call) => call.tool).join(", ");
              if (tools === "") return null;
              const what = wanted === "result" ? "results of" : "verdict of a person on";
              return <p key={wanted}>{`For the ${what} ${tools}`}</p>;
            })}
          </>
        ),
      };
    case "agent_finished":
      return {
        title: "The agent finished",
        body: (
          <>
            {event.data.outcome != null && <p>{sayOutcome(event.data.outcome)}</p>}
            <div className="atend">
              <Formatted text={event.data.result.text} />
              {event.data.result.cut && <Cut />}
            </div>
            {handed !== null && <p>{handed}</p>}
            <p>Requests to the model: {event.data.requests}</p>
            <Tokens data={event.data} />
          </>
        ),
      };
    case "agent_paused":
      return {
        title: PAUSED[event.data.reason],
        body: (
          <>
            <p>
              The last error was {event.data.error}. The agent{" "}
              {event.data.reason === "provider_away"
                ? "goes on later by itself."
                : "waits until a person lets it go on."}
            </p>
            <Block text={event.data.message} />
          </>
        ),
      };
    case "agent_failed":
      return {
        title: `The agent failed with ${event.data.error}`,
        body: <Block text={event.data.message} />,
      };
  }
}

function OnItsWay({ agentId }: { agentId: string }) {
  const answer = useAnswer(agentId);
  return (
    // It changes each second. The history around it would read that aloud.
    <p className="waiting" aria-live="off">
      {answer === null ? "Waiting for the answer." : sayAnswer(answer)}
    </p>
  );
}

/**
 * Whether the check of a refused command says all that the result says. A command that the
 * judge was unsure about can be refused too, and then the result alone says so.
 */
function isSaid(check: CommandChecked | undefined, { data }: ToolReturned): boolean {
  if (check?.data.verdict !== "refuse" || data.succeeded) return false;
  const reason = check.data.reason.text;
  return data.result.text === `The command was refused and did not run. ${reason}`;
}

/** Who decided on a command, and how. */
function sayCheck({ data, by_user }: CommandChecked, { first }: Persons): string {
  const who = data.stage === "person" ? first(by_user) : STAGE[data.stage];
  return `${who} ${VERDICT[data.verdict]}`;
}

function Check({ event }: { event: CommandChecked }) {
  const persons = usePersons();
  return (
    <div className={`check ${event.data.verdict}`}>
      <p>{`${sayCheck(event, persons)}.`}</p>
      <Reason event={event} />
    </div>
  );
}

function Reason({ event }: { event: CommandChecked }) {
  return (
    <>
      {event.data.reason.text !== "" && <Block text={event.data.reason} hidden />}
      {event.data.stage === "judge" && <Tokens data={event.data} />}
    </>
  );
}

function Tokens({ data }: { data: Parameters<typeof sayTokens>[0] }) {
  return <p className="tokens">Tokens: {sayTokens(data)}</p>;
}
