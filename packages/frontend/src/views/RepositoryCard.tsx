import { useState } from "react";

import type { GitServer, Project } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Card, Fact, Facts } from "../blocks/Card";
import { Check, Form, Input, Select } from "../blocks/Form";
import { changeProject } from "../live/projects";
import { Credential } from "./Credential";
import { GIT_SERVERS, ON_NAMING, choicesFor, requestsAt } from "./gitServer";
import { usePersons } from "./persons";
import { whyNot } from "./repositoryRule";
import { useSending } from "./sending";
import { MOVES_WHEN, startsAt } from "./startsAt";

/** Where the work of the project lies, with a way to change it. */
export function RepositoryCard({ project }: { project: Project }) {
  const { inside } = usePersons();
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
            {project.moves_start !== undefined && (
              <Fact name="Results">{onResults(project, remote)}</Fact>
            )}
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
          {project.makes_repository && (
            <p className="hint">
              The system makes this repository. A worker creates it when the first run
              begins, in the folder of repositories of the workers and under the name
              above.
              {remote === "" && " It takes no remote, so the work lies in that folder alone."}
            </p>
          )}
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
  if (project.moves_start !== true) return "stay on the branches of their threads";
  if (remote !== "") {
    return "would move the start of new threads, but nothing moves with a remote";
  }
  return project.makes_repository
    ? "a result that is taken moves the start of new threads. That is fixed for a repository that the system makes"
    : "a result that is taken moves the start of new threads";
}

function Fields({ project, done }: { project: Project; done: () => void }) {
  const before = project.remote ?? "";
  const [branch, setBranch] = useState(project.start_branch ?? "");
  const [remote, setRemote] = useState(before);
  const [lasting, setLasting] = useState(project.lasting_branches);
  const [moves, setMoves] = useState(project.moves_start === true);
  const [server, setServer] = useState<string>(project.git_server ?? "");
  // The server takes no remote for a repository that the system makes. One that was named
  // before it refused that can be removed.
  const takesRemote = !project.makes_repository || before !== "";
  // A server of an earlier version makes no request to merge.
  const canName = project.git_server !== undefined && remote.trim() !== "";
  const isNamedAnew =
    remote.trim() !== before || server !== (project.git_server ?? "");
  // The system moves the start of a repository that it made. A server of an
  // earlier version knows no such setting.
  const canMove = project.moves_start !== undefined && !project.makes_repository;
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
        ...(canMove && { moves_start: moves }),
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
          placeholder="none"
          hint="The address of the repository at a Git server, without a name and a password. A run then starts there. Another address needs its credential anew."
        />
      )}
      {canName && (
        <Select
          label="Git server"
          value={server}
          change={setServer}
          choices={choicesFor(project.git_server ?? null)}
          hint={ON_NAMING}
        />
      )}
      <Check
        label="Each thread gets a branch with a lasting name"
        checked={lasting}
        change={setLasting}
      />
      {canMove && (
        <Check
          label="A result that is taken moves the branch that threads start from"
          hint={MOVES_WHEN}
          checked={moves}
          change={setMoves}
        />
      )}
      {wrong !== null && <p role="alert">{wrong}</p>}
      <Buttons>
        <Button look="main" type="submit" disabled={sending || wrong !== null}>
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
