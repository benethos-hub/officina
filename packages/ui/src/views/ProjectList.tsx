import { useState } from "react";
import type { SubmitEvent } from "react";

import type { NewProject, Project } from "../api/types";
import { enterProject, MAX_INSTRUCTIONS, useProjects } from "../live/projects";
import { useRunsAtWork } from "../live/runs";
import { useWaiting } from "../live/waiting";
import { projectAddress } from "./address";
import { Chip } from "../blocks/Chip";
import { startsAt } from "./startsAt";
import { useSending } from "./sending";

/** Every project as a tile, and a form to enter one. */
export function ProjectList({ entering: fromStart = false }: { entering?: boolean }) {
  const projects = useProjects();
  const atWork = useRunsAtWork() ?? [];
  const waiting = useWaiting() ?? [];
  const [entering, setEntering] = useState(fromStart);

  function countIn(project: Project, list: { project_id: string | null }[]) {
    return list.filter((one) => one.project_id === project.id).length;
  }

  return (
    <section>
      <div className="head">
        <div className="grow">
          <h1>Projects</h1>
          <p className="lead">A project names a repository. Its threads hold the work.</p>
        </div>
        <button
          type="button"
          aria-expanded={entering}
          onClick={() => {
            setEntering(!entering);
          }}
        >
          New project
        </button>
      </div>
      {entering && <EnterProject />}
      {projects === null && <p className="lead">The projects are loading.</p>}
      {projects?.length === 0 && <p className="lead">There is no project yet.</p>}
      <div className="tiles">
        {projects?.map((project) => (
          <Tile
            key={project.id}
            project={project}
            atWork={countIn(project, atWork)}
            waiting={countIn(project, waiting)}
          />
        ))}
      </div>
    </section>
  );
}

interface TileProps {
  project: Project;
  atWork: number;
  waiting: number;
}

function Tile({ project, atWork, waiting }: TileProps) {
  return (
    <a className="card pad tile" href={projectAddress(project.id)}>
      <span className="marks">
        <h2>{project.name}</h2>
        {waiting > 0 && <Chip look="wait">{waiting} waiting for you</Chip>}
        {atWork > 0 && <Chip look="run">{atWork} running</Chip>}
      </span>
      {project.description !== "" && <p className="lead">{project.description}</p>}
      <p className="meta">
        {project.repository === null
          ? "Without a repository"
          : `Repository ${project.repository}`}
      </p>
    </a>
  );
}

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
function EnterProject() {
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
