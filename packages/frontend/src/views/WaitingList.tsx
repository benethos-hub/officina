import { useState } from "react";

import { Picks } from "../blocks/Filters";
import { None, Page, Section, Sheet, Tools } from "../blocks/Page";
import { PageHead } from "../blocks/PageHead";
import { isLine, isOnPoints, isResult, useWaiting } from "../live/waiting";
import type { Waiting } from "../live/waiting";
import { LastAct } from "./LastAct";
import { WaitingEntry, nameOf } from "./WaitingEntry";

type Kind = "question" | "command" | "points" | "line" | "result";

function kindOf(one: Waiting): Kind {
  if (isLine(one)) return "line";
  if (isResult(one)) return "result";
  if (isOnPoints(one)) return "points";
  return one.command === null ? "question" : "command";
}

/** The projects that something waits in, each once, with how much waits there. */
function projectsOf(waiting: Waiting[]) {
  const found = new Map<string, { value: string; label: string; count: number }>();
  for (const { project_id: id, project } of waiting) {
    if (id === null) continue;
    const one = found.get(id) ?? { value: id, label: project ?? "", count: 0 };
    found.set(id, { ...one, count: one.count + 1 });
  }
  return [...found.values()];
}

/**
 * The questions and the commands of all runs that need a person, the points on which a
 * person decides, the lines that are held while runs wait in them, and the results that did
 * not arrive.
 *
 * The filters work on what the page has loaded, which is all that waits.
 */
export function WaitingList() {
  const { waiting, complete } = useWaiting();
  const [kind, setKind] = useState<Kind | "all">("all");
  const [chosen, setChosen] = useState("");
  const projects = projectsOf(waiting);
  // The last thing of a project can be answered while its filter is picked.
  const project = projects.some((one) => one.value === chosen) ? chosen : "";
  const shown = waiting.filter(
    (one) =>
      (kind === "all" || kindOf(one) === kind) &&
      (project === "" || one.project_id === project),
  );
  const count = (of: Kind) => waiting.filter((one) => kindOf(one) === of).length;
  return (
    <Page>
      <PageHead
        title="Waiting for you"
        lead="Questions of the agents, commands that the check is unsure about, points for the memory of a project, lines that are held while something waits in them, and results that did not arrive. The oldest come first."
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
          {waiting.length === 0 && (
            <None>{complete ? "Nothing waits for you." : "The list is loading."}</None>
          )}
          {waiting.length > 0 && shown.length === 0 && (
            <None>Nothing of this kind waits for you.</None>
          )}
          {shown.map((one) => (
            <WaitingEntry key={nameOf(one)} one={one} />
          ))}
        </Section>
      </Sheet>
    </Page>
  );
}
