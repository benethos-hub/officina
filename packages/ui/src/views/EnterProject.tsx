import { useState } from "react";
import type { SubmitEvent } from "react";

import type { NewProject } from "../api/types";
import { enterProject, MAX_INSTRUCTIONS } from "../live/projects";
import { projectAddress } from "./address";
import { startsAt } from "./startsAt";
import { useSending } from "./sending";

const EMPTY = {
  name: "",
  repository: "",
  description: "",
  instructions: "",
  start_branch: "",
  remote: "",
  lasting_branches: false,
};

/** The form for a new project. The page of the project opens. */
export function EnterProject() {
  const [fields, setFields] = useState(EMPTY);
  const { sending, failed, send } = useSending();

  function enter(submitted: SubmitEvent) {
    submitted.preventDefault();
    const project: NewProject = {
      name: fields.name,
      description: fields.description,
      instructions: fields.instructions,
      lasting_branches: false,
    };
    if (fields.repository !== "") {
      project.repository = fields.repository;
      project.lasting_branches = fields.lasting_branches;
      if (fields.start_branch !== "") project.start_branch = fields.start_branch;
      if (fields.remote !== "") project.remote = fields.remote.trim();
    }
    void send(async () => {
      const entered = await enterProject(project);
      window.location.hash = projectAddress(entered.id);
    });
  }

  function text(name: Exclude<keyof typeof EMPTY, "lasting_branches">) {
    return {
      id: name,
      value: fields[name],
      onChange(changed: { target: { value: string } }) {
        setFields({ ...fields, [name]: changed.target.value });
      },
    };
  }

  const withoutRepository = fields.repository === "";
  return (
    <form className="card pad form" onSubmit={enter}>
      <label htmlFor="name">Name</label>
      <input
        {...text("name")}
        required
        maxLength={60}
        pattern="[a-z0-9]+(-[a-z0-9]+)*"
        title="Small letters and digits, with single hyphens between them."
        aria-describedby="name-hint"
      />
      <p id="name-hint" className="hint">
        Small letters, digits and hyphens. It cannot be changed later.
      </p>
      <label htmlFor="description">Description</label>
      <input {...text("description")} className="wide" />
      <label htmlFor="instructions">Instructions</label>
      <textarea
        {...text("instructions")}
        rows={5}
        maxLength={MAX_INSTRUCTIONS}
        aria-describedby="instructions-hint"
      />
      <p id="instructions-hint" className="hint">
        Every agent of this project gets them. They can be changed later.
      </p>
      <label htmlFor="repository">Repository</label>
      <input
        {...text("repository")}
        maxLength={100}
        aria-describedby="repository-hint"
      />
      <p id="repository-hint" className="hint">
        The name of a folder below the folder of repositories of the workers. Without
        one the agents work on text alone. It cannot be changed later.
      </p>
      <label htmlFor="start_branch">Threads start at the branch</label>
      <input
        {...text("start_branch")}
        disabled={withoutRepository}
        placeholder={startsAt(fields.remote)}
      />
      <label htmlFor="remote">Address of the remote</label>
      <input
        {...text("remote")}
        className="wide"
        disabled={withoutRepository}
        placeholder="none"
        aria-describedby="remote-hint"
      />
      <p id="remote-hint" className="hint">
        The address of the repository at a Git server, without a name and a password. A
        run then starts there. The page of the project takes the credential.
      </p>
      <label>
        <input
          type="checkbox"
          checked={fields.lasting_branches}
          disabled={withoutRepository}
          onChange={(changed) => {
            setFields({ ...fields, lasting_branches: changed.target.checked });
          }}
        />{" "}
        Each thread gets a branch with a lasting name
      </label>
      <button type="submit" disabled={sending || fields.name === ""}>
        Enter the project
      </button>
      {failed !== null && <p role="alert">{failed}</p>}
    </form>
  );
}
