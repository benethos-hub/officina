import { useEffect, useState } from "react";

import type { Project } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Card, Written } from "../blocks/Card";
import { Area, Form } from "../blocks/Form";
import { Page, Section, Sheet } from "../blocks/Page";
import { changeProject, MAX_INSTRUCTIONS, useProject } from "../live/projects";
import { AccessTo, useMay } from "./access";
import { forgetGiven, givenToInstructions } from "./forInstructions";
import { ProjectHead } from "./ProjectHead";
import { useSending } from "./sending";
import { Unknown } from "./Unknown";

/** The page with what every agent of a project is told. */
export function InstructionsView({ projectId }: { projectId: string }) {
  const { data: project, unknown } = useProject(projectId);
  if (unknown) return <Unknown what="project" />;
  if (project === null) return null;
  return (
    <AccessTo at={project}>
      <Page>
        <ProjectHead project={project} open="instructions" />
        <Sheet slim>
          <Section title="Instructions of the project" bare>
            <Instructions project={project} />
          </Section>
        </Sheet>
      </Page>
    </AccessTo>
  );
}

const BROUGHT =
  "The words of the entry stand at the end. The entry stays in the memory as it is.";

/** The words themselves, with a way to change them. */
function Instructions({ project }: { project: Project }) {
  // A person can bring the words of an entry of the memory along.
  const [brought, setBrought] = useState(() => givenToInstructions(project.id));
  const [draft, setDraft] = useState<string | null>(() => {
    if (brought === null) return null;
    return project.instructions === "" ? brought : `${project.instructions}\n\n${brought}`;
  });
  const { sending, failed, send } = useSending();
  const mayChange = useMay("own");
  useEffect(() => forgetGiven, []);

  function close() {
    setDraft(null);
    setBrought(null);
  }

  function keep() {
    void send(async () => {
      await changeProject(project.id, { instructions: draft ?? "" });
      close();
    });
  }

  return (
    <Card
      title="Instructions"
      tools={
        mayChange &&
        draft === null && (
          <Button
            small
            onClick={() => {
              setDraft(project.instructions);
            }}
          >
            Edit
          </Button>
        )
      }
    >
      {draft === null && project.instructions === "" && (
        <p>
          None yet.
          {mayChange &&
            " Write here what holds in all work of this project, such as the language of an answer or how a change is tested."}
        </p>
      )}
      {draft === null && project.instructions !== "" && (
        <Written>{project.instructions}</Written>
      )}
      {draft !== null && (
        <Form label="Change the instructions" send={keep}>
          <Area
            label="Instructions"
            value={draft}
            change={setDraft}
            rows={10}
            maxLength={MAX_INSTRUCTIONS}
            atEnd={brought !== null}
            hint={brought === null ? undefined : BROUGHT}
          />
          <Buttons>
            <Button look="main" type="submit" disabled={sending}>
              Keep
            </Button>
            <Button onClick={close}>Cancel</Button>
          </Buttons>
          {failed !== null && <p role="alert">{failed}</p>}
        </Form>
      )}
      <p className="hint">Every agent of this project gets them.</p>
    </Card>
  );
}
