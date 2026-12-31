import { useState } from "react";

import type { Project } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { Form, Input } from "../blocks/Form";
import { archiveProject, takeBackProject } from "../live/projects";
import { useSending } from "./sending";
import { Time } from "./Time";

/** The way of a project into the archive and back. */
export function ArchiveCard({ project }: { project: Project }) {
  // A server of an earlier version has no archive.
  if (project.archived_at === undefined) {
    return (
      <Card title="Archive" dashed>
        <p>This server has no archive yet.</p>
      </Card>
    );
  }
  if (project.archived_at === null) return <Archive project={project} />;
  return <TakeBack project={project} since={project.archived_at} />;
}

function Archive({ project }: { project: Project }) {
  const { sending, failed, send } = useSending();
  return (
    <Card title="Archive">
      <p>
        An archived project leaves the lists and takes no more tasks. Nothing is deleted,
        and its name is free for another project.
      </p>
      {/* The server says what is still open. */}
      {failed !== null && <p role="alert">{failed}</p>}
      <Buttons>
        <Button
          disabled={sending}
          onClick={() => {
            void send(() => archiveProject(project.id));
          }}
        >
          Archive the project
        </Button>
      </Buttons>
    </Card>
  );
}

function TakeBack({ project, since }: { project: Project; since: string }) {
  const [name, setName] = useState(project.name);
  const { sending, failed, send } = useSending();

  function takeBack() {
    void send(() =>
      // The first try keeps the name. After a refusal a person gives another one.
      takeBackProject(project.id, failed === null ? undefined : name.trim()),
    );
  }

  return (
    <Card title="Archive">
      <p>
        The project is in the archive since <Time value={since} />. It takes no task. Its
        settings, its instructions, its attachments and its skills can still be changed.
      </p>
      <Form label="Take the project back" send={takeBack} alwaysThere>
        {failed !== null && (
          <>
            <p role="alert">{failed}</p>
            <Input
              label="New name"
              value={name}
              change={setName}
              short
              required
              maxLength={60}
              pattern="[a-z0-9]+(-[a-z0-9]+)*"
              title="Small letters and digits, with single hyphens between them."
              hint="The project comes back under this name."
            />
          </>
        )}
        <Buttons>
          <Button type="submit" disabled={sending}>
            Take the project back
          </Button>
        </Buttons>
      </Form>
    </Card>
  );
}
