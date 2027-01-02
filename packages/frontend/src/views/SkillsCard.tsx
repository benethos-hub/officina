import { useState } from "react";

import type { Project, Skill, SkillList } from "../api/types";
import { Loading } from "../blocks/Loading";
import { Button, Buttons } from "../blocks/Button";
import { Card, Fact, Facts } from "../blocks/Card";
import { Chip } from "../blocks/Chip";
import type { Look } from "../blocks/Chip";
import { Check, Form, Group, Select } from "../blocks/Form";
import { Unfold, Unfolds } from "../blocks/Unfold";
import { changeProject } from "../live/projects";
import { useSkills } from "../live/skills";
import { useMay } from "./access";
import { showHidden } from "./hidden";
import { sayNeeds } from "./needs";
import { NewestLoad } from "./NewestLoad";
import { useSending } from "./sending";
import { saySize } from "./size";
import "./skills.css";

type Chosen = NonNullable<Project["skills"]>;

const NOT_THERE = "There is no skill with this name.";

/** The skills of the server, and which of them the agents of the project may load. */
export function SkillsCard({ project, chosen }: { project: Project; chosen: Chosen }) {
  const [changing, setChanging] = useState(false);
  const { data: list, unknown } = useSkills();
  const mayChange = useMay("own");
  const canChoose = list !== null && list.skills.length + lostIn(chosen, list).length > 0;
  return (
    <Card
      title="Skills"
      tools={
        mayChange &&
        !changing &&
        canChoose && (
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
      <p>
        A skill says how one kind of work is done well. An agent loads one when its task needs
        such work.
      </p>
      <Loading unknown={unknown} />
      {list !== null &&
        (changing ? (
          <Fields
            projectId={project.id}
            chosen={chosen}
            list={list}
            done={() => {
              setChanging(false);
            }}
          />
        ) : (
          <Shown project={project} chosen={chosen} list={list} />
        ))}
    </Card>
  );
}

/** The names of a project for which there is no skill. It can name one that comes later. */
function lostIn(chosen: Chosen, { skills }: SkillList): string[] {
  if (chosen === "all") return [];
  return chosen.filter((name) => !skills.some((skill) => skill.name === name));
}

interface ShownProps {
  project: Project;
  chosen: Chosen;
  list: SkillList;
}

function Shown({ project, chosen, list }: ShownProps) {
  const lost = lostIn(chosen, list);
  return (
    <>
      {list.skills.length === 0 ? (
        <p>
          There is none yet. A skill is a folder below <code className="branch">skills</code>{" "}
          in the configuration of the server. The server reads it when it starts.
        </p>
      ) : (
        <>
          <p className="hint">
            {chosen === "all"
              ? "In this project every skill is on, also one that is added later."
              : "A person chose the skills of this project. One that is added later is off."}{" "}
            The type of an agent has to allow a skill as well.
          </p>
          <Unfolds label="Skills">
            {list.skills.map((skill) => (
              <Row
                key={skill.name}
                skill={skill}
                on={chosen === "all" || chosen.includes(skill.name)}
                project={project}
              />
            ))}
          </Unfolds>
        </>
      )}
      {lost.length > 0 && (
        <ul className="skillnames" aria-label="Names without a skill">
          {lost.map((name) => (
            <li key={name}>
              <code className="branch">{name}</code>
              <span>{NOT_THERE}</span>
            </li>
          ))}
        </ul>
      )}
      <AtServer list={list} />
    </>
  );
}

/** How a skill stands in this project, in a few words. */
function standOf(skill: Skill, on: boolean): [Look, string] {
  if (!on) return ["idle", "off"];
  if (skill.types.length === 0) return ["idle", "no type allows it"];
  if (skill.newest_load?.loaded === false) return ["bad", "could not be loaded"];
  return ["ok", "on"];
}

function Row({ skill, on, project }: { skill: Skill; on: boolean; project: Project }) {
  const [look, words] = standOf(skill, on);
  const { types, files, size, compatibility, newest_load: load } = skill;
  return (
    <Unfold
      text={<b>{skill.name}</b>}
      about={showHidden(skill.description)}
      mark={<Chip look={look}>{words}</Chip>}
      onDemand
    >
      <Facts>
        <Fact name="Needs">{sayNeeds(skill) ?? "It names nothing."}</Fact>
        {compatibility !== null && (
          <Fact name="Works where">
            <span className="written">{showHidden(compatibility)}</span>
          </Fact>
        )}
        <Fact name="For">
          {types.length === 0
            ? "No type of agent allows it, so no agent can load it."
            : `agents of the type${types.length === 1 ? "" : "s"} ${types.join(", ")}`}
        </Fact>
        <Fact name="Newest load">
          {load === null ? (
            "No agent has loaded it yet."
          ) : (
            <NewestLoad load={load} projectId={project.id} />
          )}
        </Fact>
        <Fact name="Size">
          <small>
            {files === 1 ? "1 file" : `${String(files)} files`}, {saySize(size)}
          </small>
        </Fact>
      </Facts>
    </Unfold>
  );
}

/** What is wrong with the skills at the server, for all projects. Mostly nothing is. */
function AtServer({ list: { refused, missing } }: { list: SkillList }) {
  // A name of another project stands on the page of that one.
  const ofTypes = missing.filter(({ type }) => type !== null);
  if (refused.length + ofTypes.length === 0) return null;
  return (
    <section className="atserver" aria-labelledby="skills-at-server">
      <h3 id="skills-at-server">Not usable</h3>
      <p className="hint">
        This concerns the whole server and not this project alone. The server reads its
        configuration when it starts.
      </p>
      <ul className="skillnames">
        {refused.map(({ folder, reason }) => (
          <li key={folder}>
            <code className="branch">{showHidden(folder)}</code>
            <span>{showHidden(reason)}</span>
          </li>
        ))}
        {ofTypes.map(({ name, type }) => (
          <li key={`${String(type)} ${name}`}>
            <code className="branch">{name}</code>
            <span>{`The type ${String(type)} names it. ${NOT_THERE}`}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

interface FieldsProps {
  projectId: string;
  chosen: Chosen;
  list: SkillList;
  done: () => void;
}

const CHOICES = [
  ["all", "every skill, also one that is added later"],
  ["ticked", "only those that are ticked"],
] as const;

function Fields({ projectId, chosen, list, done }: FieldsProps) {
  const lost = lostIn(chosen, list);
  const names = [...list.skills.map((skill) => skill.name), ...lost];
  const [which, setWhich] = useState<string>(chosen === "all" ? "all" : "ticked");
  // Whoever begins to choose takes away from what there is.
  const [ticked, setTicked] = useState(() => new Set(chosen === "all" ? names : chosen));
  const { sending, failed, send } = useSending();

  function tick(name: string, on: boolean) {
    const next = new Set(ticked);
    if (on) next.add(name);
    else next.delete(name);
    setTicked(next);
  }

  function keep() {
    void send(async () => {
      const skills = which === "all" ? "all" : names.filter((name) => ticked.has(name));
      await changeProject(projectId, { skills });
      done();
    });
  }

  return (
    <Form label="Change the skills" send={keep}>
      <Select
        label="Which skills are on in this project"
        value={which}
        change={setWhich}
        choices={[...CHOICES]}
        hint="A project can only leave skills out. The type of an agent has to allow a skill as well."
      />
      {which !== "all" && (
        <Group label="On in this project">
          {list.skills.map(({ name, description, types }) => (
            <Check
              key={name}
              label={name}
              hint={
                <>
                  <span className="shortened">{showHidden(description)}</span>
                  {types.length === 0 && " No type of agent allows it."}
                </>
              }
              checked={ticked.has(name)}
              change={(on) => {
                tick(name, on);
              }}
            />
          ))}
          {lost.map((name) => (
            <Check
              key={name}
              label={name}
              hint={NOT_THERE}
              checked={ticked.has(name)}
              change={(on) => {
                tick(name, on);
              }}
            />
          ))}
          {ticked.size === 0 && <p className="hint">The agents of this project load no skill.</p>}
        </Group>
      )}
      <Buttons>
        <Button look="main" type="submit" disabled={sending}>
          Keep the skills
        </Button>
        <Button onClick={done}>Cancel</Button>
      </Buttons>
      {failed !== null && <p role="alert">{failed}</p>}
    </Form>
  );
}
