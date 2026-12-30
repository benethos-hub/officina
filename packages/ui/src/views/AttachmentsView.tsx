import { useState } from "react";

import { Button } from "../blocks/Button";
import { Parts, SearchField, holds } from "../blocks/Filters";
import { Page, Sheet, Tools } from "../blocks/Page";
import { sideOf, useFiles } from "../live/files";
import { useProject } from "../live/projects";
import { ATTACHED, attachmentsAddress } from "./address";
import type { Attached } from "./address";
import { AttachedFiles } from "./AttachedFiles";
import { AttachedFolders } from "./AttachedFolders";
import { AttachedLinks } from "./AttachedLinks";
import { MAX_FOLDERS } from "./folderNames";
import { MAX_LINKS } from "./linkRule";
import { ProjectHead } from "./ProjectHead";
import { Unknown } from "./Unknown";

const NAMES: Record<Attached, { all: string; one: string }> = {
  files: { all: "Files", one: "file" },
  links: { all: "Links", one: "link" },
  folders: { all: "Folders", one: "folder" },
};

interface Props {
  projectId: string;
  /** What the page shows. */
  part: Attached;
}

/**
 * What a person gives a project for its agents: files, links or folders. A search counts in
 * all three, so that a person sees where the hits are.
 */
export function AttachmentsView({ projectId, part }: Props) {
  const { data: project, unknown } = useProject(projectId);
  const files = useFiles(projectId);
  const [words, setWords] = useState("");
  const [adding, setAdding] = useState(false);
  const [partBefore, setPartBefore] = useState(part);
  if (part !== partBefore) {
    // The words stay. The form was for the other part.
    setPartBefore(part);
    setAdding(false);
  }
  if (unknown) return <Unknown what="project" />;
  if (project === null) return null;
  // A server of an earlier version knows no links and no folders.
  const { id, name, links = [], folders = [] } = project;
  const onDisk = project.files_at === "disk";
  const fitting = {
    files: files?.filter((file) => sideOf(file) === "attachments" && holds(file.name, words)),
    links: links.filter((link) => holds(`${link.name} ${link.address}`, words)),
    folders: folders.filter((folder) => holds(folder, words)),
  };
  const hasRoom = {
    // The server puts nothing on a disk of the workers.
    files: !onDisk,
    links: links.length < MAX_LINKS,
    folders: folders.length < MAX_FOLDERS,
  };
  const rest = {
    projectId: id,
    searching: words.trim() !== "",
    adding,
    close: () => {
      setAdding(false);
    },
  };
  return (
    <Page>
      <ProjectHead project={project} open="attachments">
        {hasRoom[part] && (
          <Button
            look="main"
            aria-expanded={adding}
            onClick={() => {
              setAdding(!adding);
            }}
          >
            Add a {NAMES[part].one}
          </Button>
        )}
      </ProjectHead>
      <Tools slim>
        <SearchField label="Find an attachment" words={words} change={setWords} />
        <Parts
          label={`Attachments of ${name}`}
          parts={ATTACHED.map((one) => ({
            label: NAMES[one].all,
            address: attachmentsAddress(id, one),
            // Nobody knows how many files a person put on a disk.
            count: one === "files" && onDisk ? undefined : fitting[one]?.length,
          }))}
          open={attachmentsAddress(id, part)}
        />
      </Tools>
      {/* Each part begins at its top. */}
      <Sheet key={part} slim>
        {part === "files" && (
          <AttachedFiles fitting={fitting.files} all={files ?? []} onDisk={onDisk} {...rest} />
        )}
        {part === "links" && <AttachedLinks fitting={fitting.links} all={links} {...rest} />}
        {part === "folders" && (
          <AttachedFolders fitting={fitting.folders} all={folders} {...rest} />
        )}
      </Sheet>
    </Page>
  );
}
