import { useState } from "react";

import type { Project } from "../api/types";
import { SearchField, holds } from "../blocks/Filters";
import { Icon } from "../blocks/Icon";
import { Menu, MenuItem, MenuLine } from "../blocks/Menu";
import { NEW_PROJECT, OVERVIEW, projectAddress } from "./address";
import { sayStanding, standingOf } from "./standing";
import type { Everywhere } from "./standing";

interface Props {
  projects: Project[];
  /** The project of the bar, or none before a person opened one. */
  chosen: Project | undefined;
  /** What waits for a person and what works, in all projects. */
  all: Everywhere;
}

/** The choice of the project that the bar belongs to. */
export function ProjectMenu({ projects, chosen, all }: Props) {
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
          {chosen.name}
          <small>{sayStanding(standingOf(chosen, all))}</small>
        </span>
        <Icon name="updown" />
      </>
    );
  return (
    <Menu label="Change the project" button={button}>
      <Choices projects={projects} chosen={chosen} all={all} />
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
function Choices({ projects, chosen, all }: Props) {
  const [words, setWords] = useState("");
  const fitting = projects.filter((one) => holds(one.name, words));
  return (
    <>
      <SearchField label="Find a project" words={words} change={setWords} />
      {fitting.length === 0 && (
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
          {one.name}
        </MenuItem>
      ))}
    </>
  );
}
