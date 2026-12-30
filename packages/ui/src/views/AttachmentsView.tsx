import { useState } from "react";

import { Button } from "../blocks/Button";
import { holds } from "../blocks/Filters";
import { Page } from "../blocks/Page";
import { Tabs } from "../blocks/Tabs";
import { sideOf, useCountOfFiles, useFiles } from "../live/files";
import { useProject } from "../live/projects";
import { ATTACHED, attachmentsAddress } from "./address";
import type { Attached } from "./address";
import { WORDS } from "./attached";
import { AttachedFiles, FilesOnDisk } from "./AttachedFiles";
import { AttachedFolders } from "./AttachedFolders";
import { AttachedLinks } from "./AttachedLinks";
import { MAX_FOLDERS } from "./folderNames";
import { MAX_LINKS } from "./linkRule";
import { ProjectHead } from "./ProjectHead";
import { Unknown } from "./Unknown";

interface Props {
  projectId: string;
  /** The page that shows. */
  part: Attached;
}

/**
 * What a person gives a project for its agents. Files, links and folders have a page each,
 * and a row of tabs leads to the three. They share the words of a search and nothing else.
 */
export function AttachmentsView({ projectId, part }: Props) {
  const { data: project, unknown } = useProject(projectId);
  const files = useFiles(projectId);
  const count = useCountOfFiles(projectId, "attachments", { keep: true });
  const [words, setWords] = useState("");
  // The form for a new one while it is open, with the page that it belongs to.
  const [form, setForm] = useState<{ on: Attached } | null>(null);
  if (form !== null && form.on !== part) setForm(null);
  if (unknown) return <Unknown what="project" />;
  if (project === null) return null;
  // A server of an earlier version knows no links and no folders.
  const { id, name, links = [], folders = [] } = project;
  const onDisk = project.files_at === "disk";
  const given = files?.filter((file) => sideOf(file) === "attachments") ?? null;
  const counts = {
    // Nobody knows how many files a person put on a disk.
    files: onDisk ? undefined : (count ?? undefined),
    links: links.length,
    folders: folders.length,
  };
  const hasRoom = {
    // The server puts nothing on a disk of the workers.
    files: !onDisk,
    links: links.length < MAX_LINKS,
    folders: folders.length < MAX_FOLDERS,
  };
  const fitting = {
    files: onDisk ? undefined : given?.filter((file) => holds(file.name, words)),
    links: links.filter((link) => holds(`${link.name} ${link.address}`, words)),
    folders: folders.filter((folder) => holds(folder, words)),
  };
  const adding = form?.on === part;
  const shared = {
    projectId: id,
    words,
    search: setWords,
    fitting: {
      files: fitting.files?.length,
      links: fitting.links.length,
      folders: fitting.folders.length,
    },
    adding,
    close: () => {
      // The answer to a form can come when another one is open. That one stays.
      setForm((now) => (now === form ? null : now));
    },
  };
  return (
    <Page>
      <ProjectHead
        project={project}
        open="attachments"
        part={{
          name: WORDS[part].page,
          tabs: (
            <Tabs
              label={`Attachments of ${name}`}
              tabs={ATTACHED.map((one) => ({
                label: WORDS[one].page,
                address: attachmentsAddress(id, one),
                icon: WORDS[one].icon,
                count: counts[one],
              }))}
              open={attachmentsAddress(id, part)}
            />
          ),
        }}
      >
        {hasRoom[part] && (
          <Button
            look="main"
            aria-expanded={adding}
            onClick={() => {
              setForm(adding ? null : { on: part });
            }}
          >
            Add a {WORDS[part].one}
          </Button>
        )}
      </ProjectHead>
      {part === "files" &&
        (onDisk ? (
          <FilesOnDisk projectId={id} />
        ) : (
          <AttachedFiles shared={shared} given={given} fitting={fitting.files} />
        ))}
      {part === "links" && (
        <AttachedLinks shared={shared} all={links} fitting={fitting.links} />
      )}
      {part === "folders" && (
        <AttachedFolders shared={shared} all={folders} fitting={fitting.folders} />
      )}
    </Page>
  );
}
