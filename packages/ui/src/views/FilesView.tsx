import { useState } from "react";

import { Button } from "../blocks/Button";
import { None, Page, Section, Sheet } from "../blocks/Page";
import { Rows } from "../blocks/Rows";
import { useFiles } from "../live/files";
import { useProject } from "../live/projects";
import { AddFile } from "./AddFile";
import { FileEntry } from "./FileEntry";
import { ProjectHead } from "./ProjectHead";
import { Unknown } from "./Unknown";

/** The files of a project: what agents and persons saved, with every version. */
export function FilesView({ projectId }: { projectId: string }) {
  const { data: project, unknown } = useProject(projectId);
  const files = useFiles(projectId);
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
            files={files ?? []}
            done={() => {
              setAdding(false);
            }}
          />
        )}
        <Section title="Files" bare>
          {onDisk && (
            <p className="hint onpage">
              The files of this project lie on a disk of the workers, in the folder of the
              project below their folder for files. A person opens them there. This list
              holds what agents saved.
            </p>
          )}
          {files === null && <None>The files are loading.</None>}
          {files?.length === 0 && (
            <None>
              {onDisk
                ? "No agent saved a file yet."
                : "No file yet. An agent saves one with its tools, and a person adds one here."}
            </None>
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
        {/* The folders and the links of a project come here in a later step. */}
      </Sheet>
    </Page>
  );
}
