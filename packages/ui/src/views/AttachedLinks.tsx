import { useState } from "react";

import type { Project, ProjectLink } from "../api/types";
import { Button } from "../blocks/Button";
import { Chip } from "../blocks/Chip";
import { holds } from "../blocks/Filters";
import { LinkOutside } from "../blocks/Link";
import { Entry } from "../blocks/Rows";
import { removeLink } from "../live/foldersAndLinks";
import { AttachedPart } from "./AttachedPart";
import { showHidden } from "./hidden";
import { LinkForm } from "./LinkForm";
import { MAX_LINKS } from "./linkRule";
import { Removing } from "./Removing";

interface Props {
  project: Project;
  /** The words that a person looks for. */
  words: string;
}

/** The pages that the agents of the project may read, each under a name. */
export function AttachedLinks({ project: { id, links }, words }: Props) {
  // A server of an earlier version knows no links.
  if (links === undefined) return null;
  const shown = links.filter(({ name }) => holds(name, words));
  const names = links.map(({ name }) => name);
  return (
    <AttachedPart
      title="Links"
      hint="Pages that the agents of the project may read, such as documentation. An agent reads a page by its name and is not told the address. The coordinator knows the address. It adds or removes a link when you ask for it."
      adds={{
        what: "link",
        form: (close) => <LinkForm projectId={id} taken={names} close={close} />,
      }}
      isFull={links.length >= MAX_LINKS}
      count={shown.length}
      none="No link yet."
      words={words}
    >
      {shown.map((link) => (
        <LinkEntry
          key={link.name}
          projectId={id}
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
