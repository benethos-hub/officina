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
import { SharingCard } from "./SharingCard";
import type { Level } from "./SharingCard";
import { Unknown } from "./Unknown";

const READING: Level = {
  access: "read",
  label: "Reading",
  says:
    "They see all of the project and can download it, with its memory and histories." +
    " They change nothing in it.",
};

/** What the owner of a project can give to another user. The first is picked at the start. */
function levelsOf({ remote }: Project): [Level, Level] {
  const push =
    remote === null
      ? ""
      : " Agents that they set to work can push to the Git server of the project, with" +
        " its credential where it has one.";
  const says =
    "Besides reading all of it, they set the agents to work. They open threads, give" +
    " tasks, answer questions, stop runs, let paused work and held lines go on, and close a" +
    " thread with or without its result. Files that they send with a text become" +
    " attachments of the project. They change no setting, no link and no instructions," +
    " remove no file and decide nothing about the memory. A command that runs only when a" +
    " person allows it waits for you." +
    push +
    " The coordinator works on their texts as on yours. It changes links, instructions and" +
    " attachments, and removes files, only when you ask. Where your settings let it confirm" +
    " a result or take a point into the memory, it does so for their texts too.";
  return [READING, { access: "write", label: "Writing", says }];
}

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
            <Sharing project={project} />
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

/** Who else has access to the project. */
function Sharing({ project }: { project: Project }) {
  const mayChange = useMay("own");
  return (
    <SharingCard
      // After a hand-over the card begins anew. It would keep its old list otherwise.
      key={project.owner.id}
      at={`/api/projects/${encodeURIComponent(project.id)}`}
      thing="project"
      owner={project.owner}
      levels={levelsOf(project)}
      mayChange={mayChange}
    />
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
