import { useState } from "react";

import type { ProjectLink } from "../api/types";
import { Button } from "../blocks/Button";
import { Chip } from "../blocks/Chip";
import { LinkOutside } from "../blocks/Link";
import { Entry } from "../blocks/Rows";
import { removeLink } from "../live/foldersAndLinks";
import { AttachedPart } from "./AttachedPart";
import type { PartProps } from "./AttachedPart";
import { showHidden } from "./hidden";
import { LinkForm } from "./LinkForm";
import { MAX_LINKS } from "./linkRule";
import { Removing } from "./Removing";

/** The pages that the agents of the project may read, each under a name. */
export function AttachedLinks({
  projectId,
  fitting = [],
  all,
  ...rest
}: PartProps<ProjectLink>) {
  const { searching, adding, close } = rest;
  const names = all.map(({ name }) => name);
  return (
    <AttachedPart
      title="Links"
      hint={
        <>
          Pages that the agents of the project may read, such as documentation. An agent reads a
          page by its name and is not told the address. The coordinator knows the address. It
          adds or removes a link when you ask for it.
          {all.length >= MAX_LINKS && " The project has as many links as it can have."}
        </>
      }
      form={
        adding && {
          title: "A new link",
          fields: <LinkForm projectId={projectId} taken={names} close={close} />,
        }
      }
      none={searching ? "No link fits." : "No link yet."}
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

/** One link, with the ways to change and to remove it. Its name opens the page. */
function LinkEntry({ projectId, link, taken }: EntryProps) {
  const [open, setOpen] = useState<"changing" | "removing" | null>(null);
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
      }
    >
      {open === "changing" ? (
        <LinkForm projectId={projectId} link={link} taken={taken} close={close} />
      ) : open === "removing" ? (
        <Removing
          question={`Remove the link ${name}? The agents can no longer read that page.`}
          button="Remove the link"
          remove={() => removeLink(projectId, name)}
          keep={close}
        />
      ) : undefined}
    </Entry>
  );
}
