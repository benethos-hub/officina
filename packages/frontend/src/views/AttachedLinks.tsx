import { useState } from "react";

import type { ProjectLink } from "../api/types";
import { Button } from "../blocks/Button";
import { Chip } from "../blocks/Chip";
import { LinkOutside } from "../blocks/Link";
import { Entry } from "../blocks/Rows";
import { removeLink } from "../live/links";
import { useMay } from "./access";
import { AttachedPart } from "./AttachedPart";
import type { Shared } from "./AttachedPart";
import { showHidden } from "./hidden";
import { LinkForm } from "./LinkForm";
import { MAX_LINKS } from "./linkRule";
import { Removing } from "./Removing";

interface Props {
  shared: Shared;
  all: ProjectLink[];
  /** Those that fit what a person looks for. */
  fitting: ProjectLink[];
}

/** The sources from outside that the agents of the project may read, each under a name. */
export function AttachedLinks({ shared, all, fitting }: Props) {
  const { projectId, close } = shared;
  const names = all.map(({ name }) => name);
  const mayChange = useMay("own");
  return (
    <AttachedPart
      part="links"
      shared={shared}
      hint={
        <>
          Sources from outside that the agents of the project may read, such as the text of a page
          or the files of a public Git repository. An agent reads a source by the name of its link
          and is not told the address. The coordinator knows the address.
          {mayChange &&
            " It can add a link when you write the address in the console, and it removes one when you ask for it."}
          {all.length >= MAX_LINKS && " The project has as many links as it can have."}
        </>
      }
      count={all.length}
      form={<LinkForm projectId={projectId} taken={names} close={close} />}
    >
      {fitting.map((link) => (
        <LinkEntry
          key={link.name}
          projectId={projectId}
          link={link}
          taken={names.filter((name) => name !== link.name)}
        />
      ))}
    </AttachedPart>
  );
}

interface EntryProps {
  projectId: string;
  link: ProjectLink;
  /** The names of the other links. */
  taken: string[];
}

/** One link, with the ways to change and to remove it. Its name opens the address. */
function LinkEntry({ projectId, link, taken }: EntryProps) {
  const [open, setOpen] = useState<"changing" | "removing" | null>(null);
  const mayChange = useMay("own");
  const { name, address, inside } = link;
  const close = () => {
    setOpen(null);
  };
  return (
    <Entry
      title={
        <LinkOutside href={address} title="Opens in a new tab">
          {name}
        </LinkOutside>
      }
      about={showHidden(address)}
      when={inside && <Chip look="idle">inside the network</Chip>}
      tools={
        mayChange && (
          <>
            <Button
              small
              aria-label={`Change the link ${name}`}
              aria-expanded={open === "changing"}
              onClick={() => {
                setOpen(open === "changing" ? null : "changing");
              }}
            >
              Change
            </Button>
            <Button
              small
              aria-label={`Remove the link ${name}`}
              aria-expanded={open === "removing"}
              onClick={() => {
                setOpen(open === "removing" ? null : "removing");
              }}
            >
              Remove
            </Button>
          </>
        )
      }
    >
      {open === "changing" ? (
        <LinkForm projectId={projectId} link={link} taken={taken} close={close} />
      ) : open === "removing" ? (
        <Removing
          question={`Remove the link ${name}? The agents can no longer read what it leads to.`}
          button="Remove the link"
          remove={() => removeLink(projectId, name)}
          keep={close}
        />
      ) : undefined}
    </Entry>
  );
}
