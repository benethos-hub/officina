import { useState } from "react";
import type { ReactNode } from "react";

import type { AgentType } from "../api/types";
import type { Check, SharedPart, SkillList, Workflow } from "../api/types";
import { Loading } from "../blocks/Loading";
import { Fact, Facts, Written } from "../blocks/Card";
import { Picks } from "../blocks/Filters";
import { Fold } from "../blocks/Fold";
import { None, Section } from "../blocks/Page";
import { Entry, Rows } from "../blocks/Rows";
import { useConfigRead } from "../live/server";
import { useSkills } from "../live/skills";

type Kind = "types" | "parts" | "workflows" | "checks" | "skills";

/**
 * The files that the server read when it started: the types of agents, the texts that
 * several types share, the workflows, the checks for commands and the skills. They can be
 * looked at here and are changed in their files. Before the server has said what it read, it
 * leaves the section away.
 */
export function WhatServerRead() {
  const { data: config, unknown } = useConfigRead();
  const { data: skills, unknown: noSkills } = useSkills();
  const [kind, setKind] = useState<Kind>("types");
  if (config === null) return <Loading unknown={unknown} />;
  const kinds = [
    { value: "types" as const, label: "Types of agents", count: config.agent_types.length },
    { value: "parts" as const, label: "Shared parts", count: config.parts.length },
    { value: "workflows" as const, label: "Workflows", count: config.workflows.length },
    { value: "checks" as const, label: "Checks for commands", count: config.checks.length },
    ...(skills === null
      ? []
      : [{ value: "skills" as const, label: "Skills", count: skills.skills.length }]),
  ];
  return (
    <Section
      title="What the server read"
      tools={<Picks label="What to show" choices={kinds} picked={kind} pick={setKind} />}
    >
      {kind === "types" && (
        <Listed label="Types of agents" none="The server read no type of agents.">
          {config.agent_types.map((one) => (
            <OneType key={one.name} type={one} parts={config.parts} />
          ))}
        </Listed>
      )}
      {kind === "parts" && (
        <Listed label="Shared parts" none="The server read no shared part.">
          {config.parts.map((one) => (
            <OnePart key={one.name} part={one} />
          ))}
        </Listed>
      )}
      {kind === "workflows" && (
        <Listed label="Workflows" none="The server read no workflow.">
          {config.workflows.map((one) => (
            <OneWorkflow key={one.name} workflow={one} />
          ))}
        </Listed>
      )}
      {kind === "checks" && (
        <Listed label="Checks for commands" none="The server read no check for commands.">
          {config.checks.map((one) => (
            <OneCheck key={one.name} check={one} />
          ))}
        </Listed>
      )}
      {kind === "skills" && skills !== null && <Skills list={skills} />}
      <Loading unknown={noSkills} />
      <p className="hint">
        The server read these files when it started. They are changed in their files and not
        here.
      </p>
    </Section>
  );
}

interface ListedProps {
  label: string;
  /** What stands there without a row. */
  none: string;
  children: ReactNode[];
}

function Listed({ label, none, children }: ListedProps) {
  if (children.length === 0) return <None>{none}</None>;
  return <Rows label={label}>{children}</Rows>;
}

interface OneProps {
  name: string;
  description: string;
  /** What its file sets, as names and values. */
  facts: ReactNode;
  /** The text of the file below its head. */
  instructions: string;
}

/** One file: its name and what it is for, and folded what it says. */
function One({ name, description, facts, instructions }: OneProps) {
  return (
    <Entry title={<b>{name}</b>} about={description}>
      <Fold summary={`What the file of ${name} says`}>
        <Facts stacks>{facts}</Facts>
        {instructions !== "" && <Written>{instructions}</Written>}
      </Fold>
    </Entry>
  );
}

/** Where an agent of a type works. */
const WORKS: Record<AgentType["workplace"], string> = {
  own: "one of its own",
  parent: "the one of the agent that spawned it",
  none: "none",
};

/** How far an agent of a type reads in the memory. */
const READS: Record<AgentType["memory"], string> = {
  all: "its own points and those of every level above it",
  parent: "its own points and those of the agent that spawned it",
  own: "its own points alone",
  none: "nothing, and it keeps no points",
};

interface OneTypeProps {
  type: AgentType;
  /** All that the server read, not only those of this type. */
  parts: SharedPart[];
}

function OneType({ type, parts }: OneTypeProps) {
  const shared = parts.filter((part) => part.types.includes(type.name));
  return (
    <One
      name={type.name}
      description={type.description}
      instructions={type.instructions}
      facts={
        <>
          <Fact name="Model">
            {type.model}
            {type.effort != null && `, with the effort ${type.effort}`}
          </Fact>
          <Fact name="Tools">{listed(type.tools)}</Fact>
          <Fact name="May spawn">{listed(type.spawns)}</Fact>
          {type.workflows != null && (
            <Fact name="Is told of the workflows">{listed(type.workflows)}</Fact>
          )}
          <Fact name="Workplace">
            {WORKS[type.workplace]}
            {type.workplace === "own" && !type.keeps_work && ", and its work does not count"}
          </Fact>
          <Fact name="Commands">
            {type.checks == null ? "not checked by a file" : `checked by ${type.checks}`}
            {type.network ? ", with the network" : ", without the network"}
            {type.remote && ", with the remote of the project"}
          </Fact>
          <Fact name="Reads in the memory">{READS[type.memory]}</Fact>
          <Fact name="Skills">{type.skills === "all" ? "all" : listed(type.skills)}</Fact>
          <Fact name="Talks to a person">{type.talks_to_person ? "yes" : "no"}</Fact>
          <Fact name="Shared parts">{listed(shared.map((part) => part.name))}</Fact>
        </>
      }
    />
  );
}

function OnePart({ part }: { part: SharedPart }) {
  return (
    <One
      name={part.name}
      description={part.description}
      instructions={part.instructions}
      facts={
        <Fact name="Goes to">
          {part.types.length === 0 ? "no type" : listed(part.types)}
          {part.repository === true && ", in a project with a repository"}
          {part.repository === false && ", in a project without a repository"}
        </Fact>
      }
    />
  );
}

function OneWorkflow({ workflow }: { workflow: Workflow }) {
  return (
    <One
      name={workflow.name}
      description={workflow.description}
      instructions={workflow.instructions}
      facts={
        <>
          <Fact name="Led by">{workflow.lead}</Fact>
          <Fact name="Reviewed by">{workflow.reviewer ?? "no type"}</Fact>
        </>
      }
    />
  );
}

function OneCheck({ check }: { check: Check }) {
  return (
    <One
      name={check.name}
      description={check.description}
      instructions={check.instructions}
      facts={
        <>
          <Fact name="Judge">{check.judge}</Fact>
          <Fact name="A person">
            {check.person ? "is asked when the judge is unsure" : "is not asked"}
          </Fact>
          <Fact name="Runs at once" wide>
            <Rules rules={check.allow} />
          </Fact>
          <Fact name="Never runs" wide>
            <Rules rules={check.refuse} />
          </Fact>
        </>
      }
    />
  );
}

/** The rules of a check, one in a line. Each is a pattern for a command. */
function Rules({ rules }: { rules: string[] }) {
  if (rules.length === 0) return <>nothing</>;
  return <code className="written">{rules.join("\n")}</code>;
}

/** The skills that the server read, and the folders that it refused with the reason. */
function Skills({ list }: { list: SkillList }) {
  if (list.skills.length === 0 && list.refused.length === 0) {
    return <None>The server read no skill.</None>;
  }
  return (
    <Rows label="Skills">
      {list.skills.map((skill) => (
        <Entry
          key={skill.name}
          title={<b>{skill.name}</b>}
          about={skill.description}
          when={skill.types.length === 0 ? "no type may load it" : `for ${listed(skill.types)}`}
        />
      ))}
      {list.refused.map((one) => (
        <Entry
          key={one.folder}
          title={<b>{one.folder}</b>}
          about={`Not read. ${one.reason}`}
          when="refused"
        />
      ))}
    </Rows>
  );
}

function listed(names: string[]): string {
  return names.length === 0 ? "none" : names.join(", ");
}
