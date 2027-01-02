import { useState } from "react";

import type { Project } from "../api/types";
import { SearchField, holds } from "../blocks/Filters";
import { Icon } from "../blocks/Icon";
import { Loading } from "../blocks/Loading";
import { Menu, MenuItem, MenuLine } from "../blocks/Menu";
import { NEW_PROJECT, OVERVIEW, projectAddress } from "./address";
import { choiceOf, usePersons } from "./persons";
import { sayStanding, standingOf } from "./standing";
import type { Everywhere } from "./standing";

interface Props {
  /** Null before the load. */
  projects: Project[] | null;
  /** The server does not have the request for the list. */
  unknown: boolean;
  /** The project of the bar, or none before a person opened one. */
  chosen: Project | undefined;
  /** What waits for a person and what works, in all projects. */
  all: Everywhere;
}

/** The choice of the project that the bar belongs to. */
export function ProjectMenu({ projects, unknown, chosen, all }: Props) {
  const persons = usePersons();
  const button =
    chosen === undefined ? (
      <>
        <span className="letter">?</span>
        <span className="label">Choose a project</span>
        <Icon name="updown" />
      </>
    ) : (
      <>
        <span className="letter">{chosen.name.slice(0, 1)}</span>
        <span className="label">
          {choiceOf(chosen, persons)}
          <small>{sayStanding(standingOf(chosen, all))}</small>
        </span>
        <Icon name="updown" />
      </>
    );
  return (
    <Menu label="Change the project" button={button}>
      <Choices projects={projects} unknown={unknown} chosen={chosen} all={all} />
      <MenuLine />
      <MenuItem icon="folder" href={OVERVIEW}>
        All projects
      </MenuItem>
      <MenuItem icon="plus" href={NEW_PROJECT}>
        New project
      </MenuItem>
    </Menu>
  );
}

/** The projects of the menu. The words of the field are new each time it opens. */
function Choices({ projects, unknown, chosen, all }: Props) {
  const persons = usePersons();
  const [words, setWords] = useState("");
  const fitting = (projects ?? []).filter((one) => holds(one.name, words));
  return (
    <>
      <SearchField label="Find a project" words={words} change={setWords} />
      <Loading unknown={unknown} />
      {projects !== null && fitting.length === 0 && (
        <p>{projects.length === 0 ? "There is no project yet." : "No project fits."}</p>
      )}
      {fitting.map((one) => (
        <MenuItem
          key={one.id}
          href={projectAddress(one.id)}
          current={one.id === chosen?.id}
          mark={
            standingOf(one, all).waiting > 0 && (
              <span className="dot wait" title="Something waits for you" />
            )
          }
        >
          {choiceOf(one, persons)}
        </MenuItem>
      ))}
    </>
  );
}
