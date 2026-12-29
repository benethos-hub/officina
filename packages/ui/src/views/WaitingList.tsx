import { useState } from "react";

import type { WaitingForPerson } from "../api/types";
import { Picks } from "../blocks/Filters";
import { None, Page, Section, Sheet, Tools } from "../blocks/Page";
import { PageHead } from "../blocks/PageHead";
import { useWaiting } from "../live/waiting";
import { WaitingEntry, nameOf } from "./WaitingEntry";

type Kind = "all" | "question" | "command";

function isOf(kind: Kind, one: WaitingForPerson): boolean {
  return kind === "all" || (kind === "command") === (one.command !== null);
}

/** The projects that something waits in, each once, with how much waits there. */
function projectsOf(waiting: WaitingForPerson[]) {
  const found = new Map<string, { value: string; label: string; count: number }>();
  for (const { project_id: id, project } of waiting) {
    if (id === null) continue;
    const one = found.get(id) ?? { value: id, label: project ?? "", count: 0 };
    found.set(id, { ...one, count: one.count + 1 });
  }
  return [...found.values()];
}

/**
 * The questions and the commands of all runs that need a person.
 *
 * The filters work on what the page has loaded, which is all that waits.
 */
export function WaitingList() {
  const loaded = useWaiting();
  const waiting = loaded ?? [];
  const [kind, setKind] = useState<Kind>("all");
  const [chosen, setChosen] = useState("");
  const projects = projectsOf(waiting);
  // The last thing of a project can be answered while its filter is picked.
  const project = projects.some((one) => one.value === chosen) ? chosen : "";
  const shown = waiting.filter(
    (one) => isOf(kind, one) && (project === "" || one.project_id === project),
  );
  const count = (of: Kind) => waiting.filter((one) => isOf(of, one)).length;
  return (
    <Page>
      <PageHead
        title="Waiting for you"
        lead="Questions of the agents and commands that the check is unsure about. The oldest come first."
      />
      {waiting.length > 0 && (
        <Tools slim>
          <Picks
            label="Kind"
            choices={[
              { value: "all", label: "All", count: count("all") },
              { value: "question", label: "Questions", count: count("question") },
              { value: "command", label: "Commands", count: count("command") },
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
          {loaded === null && <None>The list is loading.</None>}
          {loaded?.length === 0 && <None>Nothing waits for you.</None>}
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
