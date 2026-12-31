import { useState } from "react";

import type { MemoryMode, Mode, Project } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Card, Fact, Facts } from "../blocks/Card";
import { Area, Check, Form, Input, Select } from "../blocks/Form";
import { changeProject } from "../live/projects";
import { useSending } from "./sending";

const WHO: Record<Mode, string> = {
  manual: "a person",
  auto: "the coordinator, a person when it is unsure",
  ai: "the coordinator",
};
const MODES = (["manual", "auto", "ai"] as const).map((one) => [one, WHO[one]] as const);
/** Of a point for the memory the coordinator can ask a person in any case. */
const MODES_OF_MEMORY = MODES.filter(([mode]) => mode !== "ai");

function ofMemory(mode: MemoryMode): MemoryMode {
  return mode === "manual" ? "manual" : "auto";
}

/** How the project works with its coordinator, with a way to change it. */
export function CoordinatorCard({ project }: { project: Project }) {
  const [changing, setChanging] = useState(false);
  return (
    <Card
      title="Coordinator and threads"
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
        <Facts>
          <Fact name="Results">confirmed by {WHO[project.results]}</Fact>
          <Fact name="Questions">answered by {WHO[project.questions]}</Fact>
          {project.memory !== undefined && (
            <Fact name="Points">taken into the memory by {WHO[ofMemory(project.memory)]}</Fact>
          )}
          <Fact name="Coordinator">
            {project.coordinator ?? "the usual type"}, with{" "}
            {project.coordinator_model ?? "the model of its type"}
          </Fact>
          <Fact name="Notices">
            {project.notices
              ? "the coordinator hears of each thread"
              : "the coordinator hears of nothing"}
          </Fact>
          <Fact name="Side by side">
            {project.threads_at_work === 1
              ? "1 thread"
              : `up to ${String(project.threads_at_work)} threads`}
          </Fact>
          {project.papers.length > 0 && (
            <Fact name="Papers">
              {project.papers.map((paper) => (
                <code key={paper} className="branch">
                  {paper}
                </code>
              ))}
            </Fact>
          )}
        </Facts>
      )}
    </Card>
  );
}

function Fields({ project, done }: { project: Project; done: () => void }) {
  // A server of an earlier version has no memory.
  const [memory, setMemory] = useState(project.memory && ofMemory(project.memory));
  const [fields, setFields] = useState({
    results: project.results,
    questions: project.questions,
    coordinator: project.coordinator ?? "",
    coordinator_model: project.coordinator_model ?? "",
    notices: project.notices,
    threads_at_work: String(project.threads_at_work),
    papers: project.papers.join("\n"),
  });
  const { sending, failed, send } = useSending();

  function keep() {
    void send(async () => {
      await changeProject(project.id, {
        ...fields,
        ...(memory !== undefined && { memory }),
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

  /** What a field needs. */
  function field<Name extends keyof typeof fields>(name: Name) {
    return {
      value: fields[name],
      change(value: (typeof fields)[Name]) {
        setFields({ ...fields, [name]: value });
      },
    };
  }

  const results = field("results");
  const questions = field("questions");
  return (
    <Form label="Change the coordinator and threads" send={keep}>
      <Select
        label="Who confirms the result of a thread"
        value={results.value}
        change={(value) => {
          results.change(value as Mode);
        }}
        choices={MODES}
      />
      <Select
        label="Who answers the question of a thread"
        value={questions.value}
        change={(value) => {
          questions.change(value as Mode);
        }}
        choices={MODES}
      />
      {memory !== undefined && (
        <Select
          label="Who takes a point into the memory"
          value={memory}
          change={(value) => {
            setMemory(value as MemoryMode);
          }}
          choices={MODES_OF_MEMORY}
          hint="With a person, the points of each thread wait for you as one question, also those that are open now."
        />
      )}
      <Input
        label="Type of the coordinator"
        {...field("coordinator")}
        short
        placeholder="the usual one"
      />
      <Input
        label="Its model"
        {...field("coordinator_model")}
        short
        placeholder="the one of its type"
      />
      <Check
        label="The coordinator hears when a thread comes to rest or asks"
        checked={fields.notices}
        change={(notices) => {
          setFields({ ...fields, notices });
        }}
      />
      <Input
        label="Threads that work side by side"
        {...field("threads_at_work")}
        short
        type="number"
        required
        min={1}
        max={20}
      />
      {project.repository !== null && (
        <Area
          label="Papers that the coordinator reads"
          {...field("papers")}
          rows={4}
          placeholder="docs"
          hint="Files or folders of the repository, one in each line. Without any it reads nothing there."
        />
      )}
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
