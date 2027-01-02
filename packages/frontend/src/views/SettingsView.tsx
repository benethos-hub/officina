import { useState } from "react";

import type { Project } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Card, Fact, Facts } from "../blocks/Card";
import { Form, Input } from "../blocks/Form";
import { Page, Section, Sheet } from "../blocks/Page";
import { changeProject, useProject } from "../live/projects";
import { AccessTo, useMay } from "./access";
import { ArchiveCard } from "./ArchiveCard";
import { CoordinatorCard } from "./CoordinatorCard";
import { DownloadCard } from "./DownloadCard";
import { OwnerCard } from "./OwnerCard";
import { ProjectHead } from "./ProjectHead";
import { RepositoryCard } from "./RepositoryCard";
import { useSending } from "./sending";
import { Unknown } from "./Unknown";

/** The settings of a project: how it works and where its work lies. */
export function SettingsView({ projectId }: { projectId: string }) {
  const { data: project, unknown } = useProject(projectId);
  if (unknown) return <Unknown what="project" />;
  if (project === null) return null;
  return (
    <AccessTo at={project}>
      <Page>
        <ProjectHead project={project} open="settings" />
        <Sheet slim>
          <Section title="Settings of the project" bare>
            <About project={project} />
            <OwnerCard project={project} />
            <CoordinatorCard project={project} />
            <RepositoryCard project={project} />
            <DownloadCard project={project} />
            <ArchiveCard project={project} />
          </Section>
        </Sheet>
      </Page>
    </AccessTo>
  );
}

/** The name of the project and what it is about. */
function About({ project }: { project: Project }) {
  const [draft, setDraft] = useState<string | null>(null);
  const { sending, failed, send } = useSending();
  const mayChange = useMay("own");

  function keep() {
    void send(async () => {
      await changeProject(project.id, { description: draft ?? "" });
      setDraft(null);
    });
  }

  return (
    <Card
      title="Project"
      tools={
        mayChange &&
        draft === null && (
          <Button
            small
            onClick={() => {
              setDraft(project.description);
            }}
          >
            Change
          </Button>
        )
      }
    >
      {draft === null ? (
        <Facts>
          <Fact name="Name">{project.name}</Fact>
          <Fact name="Description">
            {project.description === "" ? "none" : project.description}
          </Fact>
        </Facts>
      ) : (
        <Form label="Change the description" send={keep}>
          <Input label="Description" value={draft} change={setDraft} />
          <Buttons>
            <Button look="main" type="submit" disabled={sending}>
              Keep
            </Button>
            <Button
              onClick={() => {
                setDraft(null);
              }}
            >
              Cancel
            </Button>
          </Buttons>
          {failed !== null && <p role="alert">{failed}</p>}
        </Form>
      )}
      <p className="hint">The name stays as it is.</p>
    </Card>
  );
}
