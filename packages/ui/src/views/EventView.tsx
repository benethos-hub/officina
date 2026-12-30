import { memo } from "react";
import type { ReactNode } from "react";

import type { Event, Text } from "../api/types";
import { Fold } from "../blocks/Fold";
import type { CommandChecked, ToolReturned } from "../live/events";
import { useAnswer } from "../live/signs";
import { sayAnswer } from "./answers";
import { Formatted } from "./Formatted";
import { showHidden } from "./hidden";
import { sayOutcome } from "./outcome";
import { Time } from "./Time";

interface Props {
  event: Event;
  /** The name of its agent, when the run has several. */
  agent?: string | undefined;
  /** The result of a tool call, when it is there. */
  result?: ToolReturned | undefined;
  /** What the check said about the command of a tool call. */
  check?: CommandChecked | undefined;
  /** Its agent did nothing since, so what this event began is still going on. */
  last: boolean;
  /** The text of this answer is the result of the agent. The event at its end has it. */
  isResult?: boolean;
}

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
};

const STAGE = {
  rules: "The rules",
  judge: "The judge",
  person: "A person",
};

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
  const { title, body } = describe(props);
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
  last,
  isResult = false,
}: Props): { title: string; body: ReactNode } {
  switch (event.kind) {
    case "agent_started":
      return {
        title: `Agent ${event.data.agent} started with the model ${event.data.model}`,
        body: (
          <>
            <Block text={event.data.task} />
            {event.data.record !== null && (
              <Fold summary="What it was told about earlier runs">
                <Block text={event.data.record} />
              </Fold>
            )}
          </>
        ),
      };
    case "agent_went_on":
      return {
        title: "The agent goes on",
        body: <p>{WENT_ON[event.data.reason]}</p>,
      };
    case "model_requested":
      return {
        title: `Request ${String(event.data.request)} to the model`,
        body: last && <OnItsWay agentId={event.agent_id} />,
      };
    case "model_responded":
      return {
        title: "The model answered",
        body: (
          <>
            {isResult && <p>This is the result of the agent. It stands below.</p>}
            {!isResult && event.data.text.text !== "" && (
              <Block text={event.data.text} />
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
    case "tool_called":
      return {
        title: `Tool ${event.data.tool}`,
        body: (
          <>
            <Block text={event.data.arguments} hidden fold="What it was called with" />
            {check !== undefined && <Check event={check} />}
            {result !== undefined && <Result event={result} />}
            {result === undefined && last && (
              <p className="waiting">Waiting for the result.</p>
            )}
          </>
        ),
      };
    case "tool_returned":
      return {
        title: `Result of the tool ${event.data.tool}`,
        body: <Result event={event} />,
      };
    case "command_checked":
      return {
        title: `${STAGE[event.data.stage]} ${VERDICT[event.data.verdict]}`,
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
    case "branch_pushed":
      return {
        title: `The branch ${event.data.branch} was pushed to the remote`,
        body: <p>Commit {event.data.commit}</p>,
      };
    case "message_taken":
      return {
        title: "A person wrote to the agent",
        body: <Block text={event.data.text} />,
      };
    case "message_not_taken":
      return {
        title: "A message of a person came too late",
        body: <Block text={event.data.text} />,
      };
    case "agent_reminded":
      return {
        title: "The system reminded the agent of files that do not last",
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
            <p>Requests to the model: {event.data.requests}</p>
            <Tokens data={event.data} />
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

function Check({ event }: { event: CommandChecked }) {
  return (
    <div className={`check ${event.data.verdict}`}>
      <p>{`${STAGE[event.data.stage]} ${VERDICT[event.data.verdict]}.`}</p>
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

function Result({ event }: { event: ToolReturned }) {
  const { succeeded, result } = event.data;
  const words = succeeded ? "Result" : "The call failed";
  if (isLong(result.text)) {
    // What went wrong is shown without a click.
    return (
      <Fold summary={`${words}, ${sayLines(result.text)}`} open={!succeeded}>
        <Block text={result} />
      </Fold>
    );
  }
  return (
    <div className="result">
      <p>{words}</p>
      <Block text={result} />
    </div>
  );
}

/** From here on a text is folded: more lines or more characters than these. */
const LONG = { lines: 6, characters: 400 };

function isLong(text: string): boolean {
  return text.length > LONG.characters || text.split("\n").length > LONG.lines;
}

function sayLines(text: string): string {
  const lines = text.trimEnd().split("\n").length;
  return lines === 1 ? "1 line" : `${String(lines)} lines`;
}

function Tokens({
  data,
}: {
  data: { input_tokens: number; output_tokens: number };
}) {
  return (
    <p className="tokens">
      Tokens: {data.input_tokens} in, {data.output_tokens} out
    </p>
  );
}

interface BlockProps {
  text: Text;
  /** Show the characters that nobody sees. */
  hidden?: boolean;
  /** The words under which a long text is folded. Without them it is shown whole. */
  fold?: string;
}

/** A text of a run, as it is. It says when its end is missing. */
function Block({ text, hidden = false, fold }: BlockProps) {
  const shown = (
    <>
      <pre>{hidden ? showHidden(text.text) : text.text}</pre>
      {text.cut && <Cut />}
    </>
  );
  if (fold === undefined || !isLong(text.text)) return shown;
  return <Fold summary={fold}>{shown}</Fold>;
}

function Cut() {
  return <p className="cut">The end of this text was cut off.</p>;
}
