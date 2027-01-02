import { useState } from "react";

import type { ProjectDefaults } from "../api/types";
import type { NewProject } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { Fold } from "../blocks/Fold";
import { Area, Check, Form, Input } from "../blocks/Form";
import { enterProject, MAX_INSTRUCTIONS } from "../live/projects";
import { useSettings } from "../live/settings";
import { projectAddress } from "./address";
import { fromHere } from "./fromHere";
import {
  NO_REPOSITORY,
  NotStored,
  RepositoryChoice,
  credentialOf,
  keepCredential,
} from "./RepositoryChoice";
import type { RepositoryTyped } from "./RepositoryChoice";
import { whyNot } from "./repositoryRule";
import { startsAt } from "./startsAt";
import { useSending } from "./sending";
import { ValueFields, typedOf, valuesOf } from "./ValueFields";
import type { ValuesTyped } from "./ValueFields";

const EMPTY = {
  name: "",
  description: "",
  instructions: "",
  lasting_branches: false,
};

type Fields = typeof EMPTY;

/** Leave out what the form does not ask for. The server fills in the rest. */
function projectOf(fields: Fields, repository: RepositoryTyped): NewProject {
  const project: NewProject = {
    name: fields.name,
    description: fields.description,
    instructions: fields.instructions,
    lasting_branches: repository.kind !== "none" && fields.lasting_branches,
  };
  if (repository.kind === "empty") project.makes_repository = true;
  if (repository.kind === "server") {
    project.remote = repository.remote.trim();
    if (repository.branch.trim() !== "") project.start_branch = repository.branch.trim();
  }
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
  const [repository, setRepository] = useState(NO_REPOSITORY);
  // The project that is there, though its credential was not stored.
  const [notStored, setNotStored] = useState<{ id: string; why: string } | null>(null);
  // Until the server has said them, the form has no values to begin with.
  const begin = useSettings(0).data?.new_project ?? null;
  const [typed, setTyped] = useState<ValuesTyped | null>(null);
  const [lastingPicked, setLastingPicked] = useState(false);
  const lasting = lastingPicked ? fields.lasting_branches : (begin?.lasting_branches ?? false);
  const { sending, failed, send } = useSending();

  function enter() {
    const go = fromHere();
    void send(async () => {
      const project = projectOf({ ...fields, lasting_branches: lasting }, repository);
      const values = begin === null ? null : valuesOf(typed ?? typedOf(begin), begin);
      const entered = await enterProject(
        values === null ? project : withValues(project, values),
      );
      const why = await keepCredential(entered.id, credentialOf(repository));
      if (why === null) go(projectAddress(entered.id));
      else setNotStored({ id: entered.id, why });
    });
  }

  function text(name: Exclude<keyof Fields, "lasting_branches">) {
    return {
      value: fields[name],
      change(value: string) {
        setFields({ ...fields, [name]: value });
      },
    };
  }

  const server = repository.kind === "server";
  const wrong = server
    ? whyNot({ branch: repository.branch.trim(), remote: repository.remote.trim() })
    : null;
  const lacksAddress = server && repository.remote.trim() === "";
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
        <RepositoryChoice
          typed={repository}
          change={setRepository}
          withBranch
          startsAt={startsAt(repository.remote)}
        />
        <Check
          label="Each thread gets a branch with a lasting name"
          checked={lasting}
          disabled={repository.kind === "none"}
          change={(picked) => {
            setLastingPicked(true);
            setFields({ ...fields, lasting_branches: picked });
          }}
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
            disabled={
              sending || fields.name === "" || lacksAddress || wrong !== null || notStored !== null
            }
          >
            Enter the project
          </Button>
        </Buttons>
        {failed !== null && <p role="alert">{failed}</p>}
        {notStored !== null && <NotStored projectId={notStored.id} why={notStored.why} />}
      </Form>
    </Card>
  );
}
