import { useState } from "react";

import type { GitServer, Project } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Card, Fact, Facts } from "../blocks/Card";
import { Check, Form, Input, Select } from "../blocks/Form";
import { changeProject } from "../live/projects";
import { Credential } from "./Credential";
import { GIT_SERVERS, GIT_SERVER_CHOICES, ON_NAMING, requestsAt } from "./gitServer";
import { usePersons } from "./persons";
import { whyNot } from "./repositoryRule";
import { useSending } from "./sending";
import { startsAt } from "./startsAt";

/** Where the work of the project lies, with a way to change it. */
export function RepositoryCard({ project }: { project: Project }) {
  const { inside } = usePersons();
  const [changing, setChanging] = useState(false);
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
            <Fact name="Results">{onResults(project, remote)}</Fact>
            {remote !== "" && (
              <>
                <Fact name="Remote">
                  <code className="branch">{remote}</code>
                </Fact>
                {project.git_server !== undefined && (
                  <Fact name="Git server">
                    {project.git_server === null
                      ? "not named, so no request to merge is made"
                      : GIT_SERVERS[project.git_server]}
                  </Fact>
                )}
                <Fact name="Credential">
                  {project.has_credential
                    ? `stored${project.credential_by_user == null ? "" : ` by ${inside(project.credential_by_user)}`}. Nobody can read it here again.`
                    : "none"}
                </Fact>
              </>
            )}
          </Facts>
          <p className="hint">
            {project.makes_repository
              ? "A worker made it empty, or makes it when the first run begins. It lies in the folder of repositories of the workers under the name above. It takes no remote, so the work lies in that folder alone."
              : "A worker clones it from the remote when the first run begins, into the folder of repositories of the workers and under the name above. Without a credential nothing can be pushed."}
          </p>
          {requestsAt(project) !== null && !project.has_credential && (
            <p className="hint">
              The push of a result needs a credential, and none is stored.
            </p>
          )}
          {remote !== "" && <Credential key={remote} project={project} />}
        </>
      )}
    </Card>
  );
}

/** What a result that is taken does to the start of new threads. */
function onResults(project: Project, remote: string): string {
  const at = requestsAt(project);
  if (at === "github") return "are pushed to GitHub when they are taken";
  if (at !== null) return `become requests to merge at ${GIT_SERVERS[at]} when they are taken`;
  if (remote !== "") return "stay on the branches of their threads";
  return "a result that is taken moves the start of new threads";
}

function Fields({ project, done }: { project: Project; done: () => void }) {
  const before = project.remote ?? "";
  const [branch, setBranch] = useState(project.start_branch ?? "");
  const [remote, setRemote] = useState(before);
  const [lasting, setLasting] = useState(project.lasting_branches);
  const [server, setServer] = useState<string>(project.git_server ?? "");
  // Only a clone has a remote. A repository that began empty gets none.
  const takesRemote = before !== "";
  // A server of an earlier version makes no request to merge.
  const canName = project.git_server !== undefined && remote.trim() !== "";
  const isNamedAnew =
    remote.trim() !== before || server !== (project.git_server ?? "");
  const { sending, failed, send } = useSending();
  // An address that stays is not sent, so nothing is said of it.
  const wrong = whyNot({
    branch: branch.trim(),
    remote: remote.trim() === before ? "" : remote.trim(),
  });

  function keep() {
    void send(async () => {
      await changeProject(project.id, {
        start_branch: orNull(branch),
        lasting_branches: lasting,
        // An address that stays is not sent. Another one needs its credential anew.
        ...(remote.trim() !== before && { remote: orNull(remote) }),
        // The server drops the name with the address, unless it comes along.
        ...(canName && isNamedAnew && { git_server: orNull(server) as GitServer | null }),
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
      {takesRemote && (
        <Input
          label="Address of the remote"
          value={remote}
          change={setRemote}
          required
          hint="The address of the repository at a Git server, without a name and a password. It can be changed, and it cannot be taken away. Another address needs its credential anew."
        />
      )}
      {canName && (
        <Select
          label="Git server"
          value={server}
          change={setServer}
          choices={GIT_SERVER_CHOICES}
          hint={ON_NAMING}
        />
      )}
      <Check
        label="Each thread gets a branch with a lasting name"
        checked={lasting}
        change={setLasting}
      />
      {wrong !== null && <p role="alert">{wrong}</p>}
      <Buttons>
        <Button
          look="main"
          type="submit"
          disabled={sending || wrong !== null || (takesRemote && remote.trim() === "")}
        >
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
