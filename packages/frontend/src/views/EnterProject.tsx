import { useState } from "react";

import type { ProjectDefaults } from "../api/types";
import type { NewProject } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { Fold } from "../blocks/Fold";
import { Area, Check, Form, Input, Select } from "../blocks/Form";
import { enterProject, MAX_INSTRUCTIONS } from "../live/projects";
import { useSettings } from "../live/settings";
import { projectAddress } from "./address";
import { ON_PLACES, PLACES } from "./filePlace";
import { whyNot } from "./repositoryRule";
import { MOVES_WHEN, startsAt } from "./startsAt";
import { useSending } from "./sending";
import { ValueFields, typedOf, valuesOf } from "./ValueFields";
import type { ValuesTyped } from "./ValueFields";

const EMPTY = {
  name: "",
  description: "",
  instructions: "",
  makes_repository: false,
  repository: "",
  start_branch: "",
  remote: "",
  lasting_branches: false,
  moves_start: false,
  files_at: "server",
};

type Fields = typeof EMPTY;
type Ticked = "lasting_branches" | "makes_repository" | "moves_start";

/** Leave out what the form does not ask for. The server fills in the rest. */
function projectOf(fields: Fields): NewProject {
  const project: NewProject = {
    name: fields.name,
    description: fields.description,
    instructions: fields.instructions,
    lasting_branches: false,
  };
  if (fields.makes_repository) {
    // The server refuses a name, a branch and a remote beside this.
    project.makes_repository = true;
    project.lasting_branches = fields.lasting_branches;
  } else if (fields.repository !== "") {
    project.repository = fields.repository;
    project.lasting_branches = fields.lasting_branches;
    if (fields.start_branch.trim() !== "") project.start_branch = fields.start_branch.trim();
    if (fields.remote !== "") project.remote = fields.remote.trim();
    if (fields.moves_start) project.moves_start = true;
  }
  // The server keeps the files itself unless it is told otherwise.
  if (fields.files_at === "disk") project.files_at = "disk";
  return project;
}

/**
 * What a project takes of the values from the settings for all projects. The branches of
 * threads have a field of their own, and the server gives the skills itself.
 */
function withValues(project: NewProject, values: ProjectDefaults): NewProject {
  return {
    ...project,
    results: values.results,
    questions: values.questions,
    memory: values.memory,
    pinned_size: values.pinned_size,
    thread_points_size: values.thread_points_size,
    directory_size: values.directory_size,
    archive_size: values.archive_size,
    coordinator_model: values.coordinator_model,
    notices: values.notices,
    threads_at_work: values.threads_at_work,
  };
}

/** The form for a new project. The page of the project opens. */
export function EnterProject() {
  const [fields, setFields] = useState(EMPTY);
  // A server of an earlier version has no values to begin with. The form is as it was then.
  const begin = useSettings(0).data?.new_project ?? null;
  const [typed, setTyped] = useState<ValuesTyped | null>(null);
  const [lastingPicked, setLastingPicked] = useState(false);
  const lasting = lastingPicked ? fields.lasting_branches : (begin?.lasting_branches ?? false);
  const { sending, failed, send } = useSending();

  function enter() {
    void send(async () => {
      const project = projectOf({ ...fields, lasting_branches: lasting });
      const values = begin === null ? null : valuesOf(typed ?? typedOf(begin), begin);
      const entered = await enterProject(
        values === null ? project : withValues(project, values),
      );
      window.location.hash = projectAddress(entered.id);
    });
  }

  function text(name: Exclude<keyof Fields, Ticked>) {
    return {
      value: fields[name],
      change(value: string) {
        setFields({ ...fields, [name]: value });
      },
    };
  }

  const named = fields.repository !== "";
  // A branch and a remote go along with a repository that a person named, and only then.
  const wrong =
    named && !fields.makes_repository
      ? whyNot({
          repository: fields.repository,
          branch: fields.start_branch.trim(),
          remote: fields.remote.trim(),
        })
      : null;
  return (
    <Card title="New project">
      <Form label="New project" send={enter}>
        <Input
          label="Name"
          {...text("name")}
          short
          required
          maxLength={60}
          pattern="[a-z0-9]+(-[a-z0-9]+)*"
          title="Small letters and digits, with single hyphens between them."
          hint="Small letters, digits and hyphens. It cannot be changed later."
        />
        <Input label="Description" {...text("description")} />
        <Area
          label="Instructions"
          {...text("instructions")}
          rows={5}
          maxLength={MAX_INSTRUCTIONS}
          hint="Every agent of this project gets them. They can be changed later."
        />
        <Check
          label="The system makes the repository"
          hint={
            fields.makes_repository
              ? "The server gives the repository a name. A worker makes it when the first run begins."
              : undefined
          }
          checked={fields.makes_repository}
          change={(makes) => {
            setFields({ ...fields, makes_repository: makes });
          }}
        />
        {!fields.makes_repository && (
          <>
            <Input
              label="Repository"
              {...text("repository")}
              short
              maxLength={100}
              hint="The name of a folder below the folder of repositories of the workers. Without one the agents work on text alone. It cannot be changed later."
            />
            <Input
              label="Threads start at the branch"
              {...text("start_branch")}
              short
              disabled={!named}
              placeholder={startsAt(fields.remote)}
            />
            <Input
              label="Address of the remote"
              {...text("remote")}
              disabled={!named}
              placeholder="none"
              hint="The address of the repository at a Git server, without a name and a password. A run then starts there. The settings of the project take the credential and the name of the Git server."
            />
          </>
        )}
        <Check
          label="Each thread gets a branch with a lasting name"
          checked={lasting}
          disabled={!named && !fields.makes_repository}
          change={(picked) => {
            setLastingPicked(true);
            setFields({ ...fields, lasting_branches: picked });
          }}
        />
        {fields.makes_repository ? (
          <p className="hint">
            A result that is taken moves the start of new threads in a repository that the
            system makes.
          </p>
        ) : (
          <Check
            label="A result that is taken moves the branch that threads start from"
            hint={MOVES_WHEN}
            checked={fields.moves_start}
            disabled={!named}
            change={(moves) => {
              setFields({ ...fields, moves_start: moves });
            }}
          />
        )}
        <Select
          label="The files of the project lie"
          {...text("files_at")}
          choices={PLACES}
          hint={`${ON_PLACES} The place can change while the project has no files.`}
        />
        {begin !== null && (
          <Fold summary="What it begins with, from the settings for all projects">
            {/* The fold is no part of the grid of the form. Its fields get one of their own. */}
            <div className="fields">
              <ValueFields values={typed ?? typedOf(begin)} change={setTyped} withoutBranches />
            </div>
          </Fold>
        )}
        {wrong !== null && <p role="alert">{wrong}</p>}
        <Buttons>
          <Button
            look="main"
            type="submit"
            disabled={sending || fields.name === "" || wrong !== null}
          >
            Enter the project
          </Button>
        </Buttons>
        {failed !== null && <p role="alert">{failed}</p>}
      </Form>
    </Card>
  );
}
