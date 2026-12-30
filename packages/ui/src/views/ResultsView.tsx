import { useState } from "react";

import type { ProjectFile } from "../api/types";
import { SearchField, holds } from "../blocks/Filters";
import { None, Page, Section, Sheet, Tools } from "../blocks/Page";
import { Rows } from "../blocks/Rows";
import { sideOf, useFiles } from "../live/files";
import { useProject } from "../live/projects";
import { sayCopies } from "./copies";
import { FileEntry } from "./FileEntry";
import { ProjectHead } from "./ProjectHead";
import { Unknown } from "./Unknown";

/** What came out of a project: the files that its agents saved, with every version. */
export function ResultsView({ projectId }: { projectId: string }) {
  const { data: project, unknown } = useProject(projectId);
  const results = useFiles(projectId)?.filter((file) => sideOf(file) === "results") ?? null;
  const [words, setWords] = useState("");
  if (unknown) return <Unknown what="project" />;
  if (project === null) return null;
  // On a disk the server keeps the list alone. It takes no file and hands none out.
  const onDisk = project.files_at === "disk";
  const shown = results?.filter(({ name }) => holds(name, words)) ?? [];
  return (
    <Page>
      <ProjectHead project={project} open="results" />
      {results !== null && results.length > 0 && (
        <Tools slim>
          <SearchField label="Find a result" words={words} change={setWords} />
        </Tools>
      )}
      <Sheet slim>
        <Section title="Results" bare>
          <p className="hint onpage">
            {onDisk
              ? "Agents save here what they made. The files lie on a disk of the workers, in the folder of the project below their folder for files. You open them there."
              : "Agents save here what they made. You can give a file a new version, for example one with corrections."}
            {sayCopies(results ?? [])}
          </p>
          {shown.length > 0 ? (
            <Rows label="Results">
              {shown.map((file) => (
                <FileEntry
                  key={file.name}
                  projectId={projectId}
                  file={file}
                  onDisk={onDisk}
                />
              ))}
            </Rows>
          ) : (
            <None>{sayNone(results)}</None>
          )}
        </Section>
      </Sheet>
    </Page>
  );
}

function sayNone(results: ProjectFile[] | null): string {
  if (results === null) return "The results are loading.";
  return results.length === 0 ? "No result yet." : "No result fits.";
}
