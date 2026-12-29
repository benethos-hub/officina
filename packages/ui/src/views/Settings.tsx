import { useState } from "react";
import type { SubmitEvent } from "react";

import type { Mode, Project } from "../api/types";
import { changeProject } from "../live/projects";
import { useSending } from "./sending";
import { startsAt } from "./startsAt";

const WHO: Record<Mode, string> = {
  manual: "a person",
  auto: "the coordinator, a person when it is unsure",
  ai: "the coordinator",
};
const MODES: Mode[] = ["manual", "auto", "ai"];

/** How the project works with its coordinator, with a way to change it. */
export function Settings({ project }: { project: Project }) {
  const [changing, setChanging] = useState(false);
  return (
    <section className="card pad" aria-label="Settings">
      <h2>Settings</h2>
      {changing ? (
        <Fields
          project={project}
          done={() => {
            setChanging(false);
          }}
        />
      ) : (
        <>
          <dl>
            <dt>Results</dt>
            <dd>confirmed by {WHO[project.results]}</dd>
            <dt>Questions</dt>
            <dd>answered by {WHO[project.questions]}</dd>
            <dt>Coordinator</dt>
            <dd>
              {project.coordinator ?? "the usual type"}, with{" "}
              {project.coordinator_model ?? "the model of its type"}
            </dd>
            <dt>Notices</dt>
            <dd>
              {project.notices
                ? "the coordinator hears of each thread"
                : "the coordinator hears of nothing"}
            </dd>
            <dt>Side by side</dt>
            <dd>
              {project.threads_at_work === 1
                ? "1 thread"
                : `up to ${String(project.threads_at_work)} threads`}
            </dd>
            {project.papers.length > 0 && (
              <>
                <dt>Papers</dt>
                <dd>
                  {project.papers.map((paper) => (
                    <code key={paper} className="branch">
                      {paper}
                    </code>
                  ))}
                </dd>
              </>
            )}
          </dl>
          <button
            type="button"
            className="below"
            onClick={() => {
              setChanging(true);
            }}
          >
            Change
          </button>
        </>
      )}
    </section>
  );
}

function Fields({ project, done }: { project: Project; done: () => void }) {
  const [fields, setFields] = useState({
    description: project.description,
    start_branch: project.start_branch ?? "",
    // A server of an earlier version says nothing about it.
    remote: project.remote ?? "",
    lasting_branches: project.lasting_branches,
    results: project.results,
    questions: project.questions,
    coordinator: project.coordinator ?? "",
    coordinator_model: project.coordinator_model ?? "",
    notices: project.notices,
    threads_at_work: String(project.threads_at_work),
    papers: project.papers.join("\n"),
  });
  const { sending, failed, send } = useSending();
  const withoutRepository = project.repository === null;

  function keep(submitted: SubmitEvent) {
    submitted.preventDefault();
    const { remote, ...rest } = fields;
    void send(async () => {
      await changeProject(project.id, {
        ...rest,
        ...(remote.trim() !== (project.remote ?? "") && { remote: orNull(remote) }),
        start_branch: orNull(fields.start_branch),
        coordinator: orNull(fields.coordinator),
        coordinator_model: orNull(fields.coordinator_model),
        threads_at_work: Number(fields.threads_at_work),
        papers: fields.papers
          .split("\n")
          .map((one) => one.trim())
          .filter((one) => one !== ""),
      });
      done();
    });
  }

  /** What a field with a text needs. */
  function text(
    name:
      | "description"
      | "start_branch"
      | "remote"
      | "coordinator"
      | "coordinator_model"
      | "papers",
  ) {
    return {
      id: `setting-${name}`,
      className: "wide",
      value: fields[name],
      onChange(changed: { target: { value: string } }) {
        setFields({ ...fields, [name]: changed.target.value });
      },
    };
  }

  function mode(name: "results" | "questions") {
    return (
      <select
        id={`setting-${name}`}
        className="wide"
        value={fields[name]}
        onChange={(changed) => {
          setFields({ ...fields, [name]: changed.target.value as Mode });
        }}
      >
        {MODES.map((one) => (
          <option key={one} value={one}>
            {WHO[one]}
          </option>
        ))}
      </select>
    );
  }

  return (
    <form className="form" onSubmit={keep}>
      <label htmlFor="setting-description">Description</label>
      <input {...text("description")} />
      <label htmlFor="setting-results">Who confirms the result of a thread</label>
      {mode("results")}
      <label htmlFor="setting-questions">Who answers the question of a thread</label>
      {mode("questions")}
      <label htmlFor="setting-coordinator">Type of the coordinator</label>
      <input {...text("coordinator")} placeholder="the usual one" />
      <label htmlFor="setting-coordinator_model">Its model</label>
      <input {...text("coordinator_model")} placeholder="the one of its type" />
      <label>
        <input
          type="checkbox"
          checked={fields.notices}
          onChange={(changed) => {
            setFields({ ...fields, notices: changed.target.checked });
          }}
        />{" "}
        The coordinator hears when a thread comes to rest or asks
      </label>
      <label htmlFor="setting-threads_at_work">Threads that work side by side</label>
      <input
        id="setting-threads_at_work"
        type="number"
        required
        min={1}
        max={20}
        value={fields.threads_at_work}
        onChange={(changed) => {
          setFields({ ...fields, threads_at_work: changed.target.value });
        }}
      />
      {!withoutRepository && (
        <>
          <label htmlFor="setting-papers">Papers that the coordinator reads</label>
          <textarea {...text("papers")} rows={4} placeholder="docs" />
          <p className="hint">
            Files or folders of the repository, one in each line. Without any it reads
            nothing there.
          </p>
          <label htmlFor="setting-start_branch">Threads start at the branch</label>
          <input {...text("start_branch")} placeholder={startsAt(fields.remote)} />
          <label htmlFor="setting-remote">Address of the remote</label>
          <input {...text("remote")} placeholder="none" />
          <p className="hint">
            The address of the repository at a Git server, without a name and a password.
            A run then starts there. Another address needs its credential anew.
          </p>
          <label>
            <input
              type="checkbox"
              checked={fields.lasting_branches}
              onChange={(changed) => {
                setFields({ ...fields, lasting_branches: changed.target.checked });
              }}
            />{" "}
            Each thread gets a branch with a lasting name
          </label>
        </>
      )}
      <span className="marks">
        <button type="submit" disabled={sending}>
          Keep the settings
        </button>
        <button type="button" onClick={done}>
          Cancel
        </button>
      </span>
      {failed !== null && <p role="alert">{failed}</p>}
    </form>
  );
}

function orNull(text: string): string | null {
  return text.trim() === "" ? null : text.trim();
}
