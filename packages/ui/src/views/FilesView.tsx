import { useState } from "react";

import { Button } from "../blocks/Button";
import { None, Page, Section, Sheet } from "../blocks/Page";
import { Rows } from "../blocks/Rows";
import { sideOf, useFiles } from "../live/files";
import { useProject } from "../live/projects";
import { AddFile } from "./AddFile";
import { FileEntry } from "./FileEntry";
import { ProjectHead } from "./ProjectHead";
import { Unknown } from "./Unknown";

/** The files that a person gave a project for its agents, with every version. */
export function FilesView({ projectId }: { projectId: string }) {
  const { data: project, unknown } = useProject(projectId);
  const all = useFiles(projectId);
  const files = all?.filter((file) => sideOf(file) === "attachments") ?? null;
  const [adding, setAdding] = useState(false);
  if (unknown) return <Unknown what="project" />;
  if (project === null) return null;
  // On a disk the server keeps the list alone. It takes no file and hands none out.
  const onDisk = project.files_at === "disk";
  return (
    <Page>
      <ProjectHead project={project} open="files">
        {!onDisk && (
          <Button
            look="main"
            aria-expanded={adding}
            onClick={() => {
              setAdding(!adding);
            }}
          >
            Add a file
          </Button>
        )}
      </ProjectHead>
      <Sheet slim>
        {adding && !onDisk && (
          <AddFile
            projectId={projectId}
            files={all ?? []}
            done={() => {
              setAdding(false);
            }}
          />
        )}
        <Section title="Files" bare>
          {onDisk && (
            <p className="hint onpage">
              The files of this project lie on a disk of the workers, in the folder of the
              project below their folder for files. A person puts a file there by hand, and
              the agents read it. This page does not see that folder.
            </p>
          )}
          {files === null && <None>The files are loading.</None>}
          {files?.length === 0 && !onDisk && (
            <None>No file yet. The agents read what a person adds here.</None>
          )}
          {files !== null && files.length > 0 && (
            <Rows label="Files">
              {files.map((file) => (
                <FileEntry
                  key={file.name}
                  projectId={projectId}
                  file={file}
                  onDisk={onDisk}
                />
              ))}
            </Rows>
          )}
        </Section>
      </Sheet>
    </Page>
  );
}
