import { useState } from "react";

import type { Project } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Card, Fact, Facts } from "../blocks/Card";
import { Check, Form, Input } from "../blocks/Form";
import { changeProject } from "../live/projects";
import { Credential } from "./Credential";
import { useSending } from "./sending";
import { startsAt } from "./startsAt";

/** Where the work of the project lies, with a way to change it. */
export function RepositoryCard({ project }: { project: Project }) {
  const [changing, setChanging] = useState(false);
  // A server of an earlier version says nothing about a remote.
  const remote = project.remote ?? "";
  if (project.repository === null) {
    return (
      <Card title="Repository">
        <p>None. The agents work on text alone.</p>
      </Card>
    );
  }
  return (
    <Card
      title="Repository"
      tools={
        !changing && (
          <Button
            small
            onClick={() => {
              setChanging(true);
            }}
          >
            Change
          </Button>
        )
      }
    >
      {changing ? (
        <Fields
          project={project}
          done={() => {
            setChanging(false);
          }}
        />
      ) : (
        <>
          <Facts>
            <Fact name="Name">
              <code className="branch">{project.repository}</code>
            </Fact>
            <Fact name="Threads start at">
              {project.start_branch === null ? (
                startsAt(remote)
              ) : (
                <code className="branch">{project.start_branch}</code>
              )}
            </Fact>
            <Fact name="Branches">
              {project.lasting_branches
                ? "each thread has one with a lasting name"
                : "each run leaves its own"}
            </Fact>
            {remote !== "" && (
              <>
                <Fact name="Remote">
                  <code className="branch">{remote}</code>
                </Fact>
                <Fact name="Credential">
                  {project.has_credential
                    ? "stored. Nobody can read it here again."
                    : "none"}
                </Fact>
              </>
            )}
          </Facts>
          {project.makes_repository && (
            <p className="hint">
              The system makes this repository. A worker creates it when the first run
              begins, in the folder of repositories of the workers and under the name
              above.
              {remote === "" && " It has no remote, so the work lies in that folder alone."}
            </p>
          )}
          {remote !== "" && <Credential key={remote} project={project} />}
        </>
      )}
    </Card>
  );
}

function Fields({ project, done }: { project: Project; done: () => void }) {
  const before = project.remote ?? "";
  const [branch, setBranch] = useState(project.start_branch ?? "");
  const [remote, setRemote] = useState(before);
  const [lasting, setLasting] = useState(project.lasting_branches);
  const { sending, failed, send } = useSending();

  function keep() {
    void send(async () => {
      await changeProject(project.id, {
        start_branch: orNull(branch),
        lasting_branches: lasting,
        // An address that stays is not sent. Another one needs its credential anew.
        ...(remote.trim() !== before && { remote: orNull(remote) }),
      });
      done();
    });
  }

  return (
    <Form label="Change the repository" send={keep}>
      <Input
        label="Threads start at the branch"
        value={branch}
        change={setBranch}
        short
        placeholder={startsAt(remote)}
      />
      <Input
        label="Address of the remote"
        value={remote}
        change={setRemote}
        placeholder="none"
        hint="The address of the repository at a Git server, without a name and a password. A run then starts there. Another address needs its credential anew."
      />
      <Check
        label="Each thread gets a branch with a lasting name"
        checked={lasting}
        change={setLasting}
      />
      <Buttons>
        <Button look="main" type="submit" disabled={sending}>
          Keep the settings
        </Button>
        <Button onClick={done}>Cancel</Button>
      </Buttons>
      {failed !== null && <p role="alert">{failed}</p>}
    </Form>
  );
}

function orNull(text: string): string | null {
  return text.trim() === "" ? null : text.trim();
}
