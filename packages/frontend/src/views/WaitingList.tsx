import { useState } from "react";

import { Picks } from "../blocks/Filters";
import { Loading } from "../blocks/Loading";
import { None, Page, Section, Sheet, Tools } from "../blocks/Page";
import { PageHead } from "../blocks/PageHead";
import { isLine, isOnPoints, isPause, isResult, useWaiting } from "../live/waiting";
import type { Waiting } from "../live/waiting";
import { MayDoAll } from "./access";
import { LastAct } from "./LastAct";
import { useChoiceOf } from "./persons";
import { WaitingEntry, nameOf } from "./WaitingEntry";
import { EveryPause } from "./WaitingPause";

type Kind = "question" | "command" | "points" | "line" | "pause" | "result";

function kindOf(one: Waiting): Kind {
  if (isLine(one)) return "line";
  if (isResult(one)) return "result";
  if (isOnPoints(one)) return "points";
  if (isPause(one)) return "pause";
  return one.command === null ? "question" : "command";
}

/** The projects that something waits in, each once, with how much waits there. */
function projectsOf(waiting: Waiting[], choice: ReturnType<typeof useChoiceOf>) {
  const found = new Map<string, { value: string; label: string; count: number }>();
  for (const { project_id: id, project } of waiting) {
    if (id === null) continue;
    const one = found.get(id) ?? { value: id, label: choice(id, project ?? ""), count: 0 };
    found.set(id, { ...one, count: one.count + 1 });
  }
  return [...found.values()];
}

/**
 * The questions and the commands of all runs that need a person, the points and the results
 * on which a person decides, the lines that are held while runs wait in them, and the agents
 * that are paused until a person ends that.
 *
 * The filters work on what the page has loaded, which is all that waits.
 */
export function WaitingList() {
  const { waiting, complete, unknown } = useWaiting();
  const [kind, setKind] = useState<Kind | "all">("all");
  const [chosen, setChosen] = useState("");
  const projects = projectsOf(waiting, useChoiceOf());
  // The last thing of a project can be answered while its filter is picked.
  const project = projects.some((one) => one.value === chosen) ? chosen : "";
  const shown = waiting.filter(
    (one) =>
      (kind === "all" || kindOf(one) === kind) &&
      (project === "" || one.project_id === project),
  );
  const count = (of: Kind) => waiting.filter((one) => kindOf(one) === of).length;
  return (
    <MayDoAll>
      <Page>
        <PageHead
          title="Waiting for you"
          lead="Questions of the agents, commands that the check is unsure about, points for the memory of a project, lines that are held while something waits in them, agents that are paused until you put something in order, and results of threads. The oldest come first."
        />
        {waiting.length > 0 && (
          <Tools slim>
            <Picks
              label="Kind"
              choices={[
                { value: "all", label: "All", count: waiting.length },
                { value: "question", label: "Questions", count: count("question") },
                { value: "command", label: "Commands", count: count("command") },
                { value: "points", label: "Memory", count: count("points") },
                { value: "line", label: "Held lines", count: count("line") },
                { value: "pause", label: "Pauses", count: count("pause") },
                { value: "result", label: "Results", count: count("result") },
              ]}
              picked={kind}
              pick={setKind}
            />
            {projects.length > 1 && (
              <Picks
                label="Project"
                named
                choices={[{ value: "", label: "All" }, ...projects]}
                picked={project}
                pick={setChosen}
              />
            )}
          </Tools>
        )}
        <Sheet slim>
          <Section title="What waits for you" bare>
            <LastAct />
            <Loading unknown={unknown}>
              {!complete && waiting.length === 0 && "The list is loading."}
            </Loading>
            {waiting.length === 0 && complete && !unknown && <None>Nothing waits for you.</None>}
            {waiting.length > 0 && shown.length === 0 && (
              <None>Nothing of this kind waits for you.</None>
            )}
            <EveryPause pauses={shown.filter(isPause)} />
            {shown.map((one) => (
              <WaitingEntry key={nameOf(one)} one={one} />
            ))}
          </Section>
        </Sheet>
      </Page>
    </MayDoAll>
  );
}
