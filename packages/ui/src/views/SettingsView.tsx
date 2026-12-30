import { useState } from "react";

import type { Project } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Card, Fact, Facts } from "../blocks/Card";
import { Form, Input } from "../blocks/Form";
import { Page, Section, Sheet } from "../blocks/Page";
import { changeProject, useProject } from "../live/projects";
import type { SettingsCard } from "./address";
import { ArchiveCard } from "./ArchiveCard";
import { CoordinatorCard } from "./CoordinatorCard";
import { FilesCard } from "./FilesCard";
import { FoldersCard } from "./FoldersCard";
import { LinksCard } from "./LinksCard";
import { MemoryCard } from "./MemoryCard";
import { ProjectHead } from "./ProjectHead";
import { RepositoryCard } from "./RepositoryCard";
import { useSending } from "./sending";
import { SkillsCard } from "./SkillsCard";
import { Unknown } from "./Unknown";

interface Props {
  projectId: string;
  /** The card that a link leads to. */
  card?: SettingsCard | undefined;
}

/** The settings of a project: how it works and where its work lies. */
export function SettingsView({ projectId, card }: Props) {
  const { data: project, unknown } = useProject(projectId);
  if (unknown) return <Unknown what="project" />;
  if (project === null) return null;
  return (
    <Page>
      <ProjectHead project={project} open="settings" />
      <Sheet slim>
        <Section title="Settings of the project" bare>
          <About project={project} />
          <CoordinatorCard project={project} />
          <MemoryCard project={project} led={card === "memory"} />
          <SkillsCard project={project} />
          <RepositoryCard project={project} />
          <FoldersCard project={project} />
          <LinksCard project={project} />
          <FilesCard project={project} />
          <ArchiveCard project={project} />
        </Section>
      </Sheet>
    </Page>
  );
}

/** The name of the project and what it is about. */
function About({ project }: { project: Project }) {
  const [draft, setDraft] = useState<string | null>(null);
  const { sending, failed, send } = useSending();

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
