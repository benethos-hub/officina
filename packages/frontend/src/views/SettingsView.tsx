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
    " They can have its repository packed anew for that. They change nothing else in it.",
};

/** What the owner of a project can give to another user. The first is picked at the start. */
function levelsOf({ remote, has_credential }: Project): [Level, Level] {
  const push =
    remote === null
      ? ""
      : " Agents that they set to work can push to the Git server of the project, with" +
        " its credential where it has one. A plain push that their task asks for can run" +
        " without a question to you.";
  const held =
    remote !== null && has_credential
      ? " Somebody who writes here can get hold of that credential, so use one that" +
        " reaches this repository alone."
      : "";
  const says =
    "They read all of it and set the agents to work. They open and close threads, with or" +
    " without the result, give tasks, answer questions, stop runs and let paused work and" +
    " held lines go on. Files sent with their texts become attachments. They change no" +
    " setting, link or instructions, remove no file and decide on no point of the memory" +
    " themselves. A command that a person has to allow waits for you." +
    push +
    held +
    " For their texts too, the coordinator confirms results and takes points into the" +
    " memory where your settings let it. It changes links, instructions and attachments," +
    " and removes files, only when you ask.";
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
