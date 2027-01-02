import type { PointQuestion } from "../api/types";
import type { Step } from "../blocks/PageHead";
import { useMay } from "./access";
import { projectAddress, runAddress, threadAddress } from "./address";
import { AskedPoint } from "./AskedPoint";
import { PointsToDecide } from "./PointsToDecide";

interface Props {
  question: PointQuestion;
  /** For a low place, as above a text field. Reasons are folded. */
  short?: boolean;
  /** The card stands on a page of its project. The way begins below it. */
  inProject?: boolean;
}

/** Points on which a person decides: one that the coordinator asks about, or several. */
export function OnPoints({ question, short = false, inProject = false }: Props) {
  const mayDecide = useMay("own");
  const [first] = question.points;
  // The card asks for a decision and holds nothing else.
  if (!mayDecide || first === undefined) return null;
  const way = wayTo(question).slice(inProject ? 1 : 0);
  if (question.question === null) return <PointsToDecide question={question} way={way} />;
  return (
    <AskedPoint
      question={question}
      point={first}
      way={[...way, ...runOf(question)]}
      short={short}
    />
  );
}

/** The way to the thread that the points come from. The console belongs to its project. */
function wayTo({ project_id: id, project, thread_id: threadId, thread }: PointQuestion): Step[] {
  const first = { label: project, address: projectAddress(id) };
  if (threadId === null) return [first];
  return [first, { label: thread ?? "", address: threadAddress(threadId) }];
}

/** The run in which an agent marked the point. */
function runOf({ points, thread_id: thread }: PointQuestion): Step[] {
  const found = points[0]?.found_by;
  if (found == null) return [];
  const label = `Run ${String(found.place)}${thread === null ? " of the console" : ""}`;
  return [{ label, address: runAddress(found.run_id) }];
}
