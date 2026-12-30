import { useState } from "react";

import { SearchField, holds } from "../blocks/Filters";
import { None, Page, Section, Sheet, Tools } from "../blocks/Page";
import { sideOf, useFiles } from "../live/files";
import { useProject } from "../live/projects";
import { AttachedFiles } from "./AttachedFiles";
import { AttachedFolders } from "./AttachedFolders";
import { AttachedLinks } from "./AttachedLinks";
import { ProjectHead } from "./ProjectHead";
import { Unknown } from "./Unknown";

/** What a person gives a project for its agents: files, links and folders. */
export function AttachmentsView({ projectId }: { projectId: string }) {
  const { data: project, unknown } = useProject(projectId);
  const files = useFiles(projectId);
  const [words, setWords] = useState("");
  if (unknown) return <Unknown what="project" />;
  if (project === null) return null;
  const { links = [], folders = [] } = project;
  const attached = files?.filter((file) => sideOf(file) === "attachments") ?? [];
  const names = [...[...attached, ...links].map(({ name }) => name), ...folders];
  const searching = words.trim() !== "";
  return (
    <Page>
      <ProjectHead project={project} open="attachments" />
      {(names.length > 0 || searching) && (
        <Tools slim>
          <SearchField label="Find an attachment" words={words} change={setWords} />
        </Tools>
      )}
      <Sheet slim>
        {searching && !names.some((name) => holds(name, words)) && (
          <Section title="Attachments" bare>
            <None>No attachment fits.</None>
          </Section>
        )}
        <AttachedFiles project={project} files={files} words={words} />
        <AttachedLinks project={project} words={words} />
        <AttachedFolders project={project} words={words} />
      </Sheet>
    </Page>
  );
}
