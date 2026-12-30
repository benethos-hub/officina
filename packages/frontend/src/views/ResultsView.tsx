import { useState } from "react";

import type { Project } from "../api/types";
import { SearchField } from "../blocks/Filters";
import { LongList, useSoFar } from "../blocks/LongList";
import { None, Page, Section, Sheet, Tools } from "../blocks/Page";
import { Rows } from "../blocks/Rows";
import { countOf, useFilePage } from "../live/files";
import { useProject } from "../live/projects";
import { useComesBack } from "../live/removedFiles";
import { sayCopies } from "./copies";
import { FileEntry } from "./FileEntry";
import { ALL_FILES, FileFilters } from "./FileFilters";
import { ProjectHead } from "./ProjectHead";
import { RemovedFiles } from "./RemovedFiles";
import { Unknown } from "./Unknown";

/** What came out of a project: the files that its agents saved, with every version. */
export function ResultsView({ projectId }: { projectId: string }) {
  const { data: project, unknown } = useProject(projectId);
  if (unknown) return <Unknown what="project" />;
  if (project === null) return null;
  return (
    <Page>
      <ProjectHead project={project} open="results" />
      <Results project={project} />
    </Page>
  );
}

function Results({ project }: { project: Project }) {
  const [words, setWords] = useState("");
  const [picked, setPicked] = useState(ALL_FILES);
  const filter = { ...picked, text: words.trim() };
  const soFar = useSoFar({ filter: JSON.stringify(filter) });
  const { data: page, unknown } = useFilePage(project.id, "results", filter, soFar.most);
  const comesBack = useComesBack(project.id);
  const files = page?.files ?? [];
  // On a disk the server keeps the list alone. It takes no file and hands none out.
  const onDisk = project.files_at === "disk";
  return (
    <>
      {page !== null && page.total > 0 && (
        <Tools slim>
          <SearchField label="Find a result" words={words} change={setWords} />
          <FileFilters picked={picked} pick={setPicked} page={page} />
        </Tools>
      )}
      <Sheet slim>
        <Section title="Results" bare>
          <p className="hint onpage">
            {onDisk
              ? "Agents save here what they made. The files lie on a disk of the workers, in the folder of the project below their folder for files. You open them there."
              : "Agents save here what they made. You can give a file a new version, for example one with corrections."}
            {sayCopies(files)}
          </p>
          {page !== null && files.length > 0 ? (
            <LongList soFar={soFar} shown={files.length} of={countOf(page, picked.group)}>
              <Rows label="Results">
                {files.map((file) => (
                  <FileEntry
                    key={file.name}
                    projectId={project.id}
                    file={file}
                    onDisk={onDisk}
                    comesBack={comesBack}
                  />
                ))}
              </Rows>
            </LongList>
          ) : (
            <None>{sayNone(page?.total, unknown)}</None>
          )}
          <RemovedFiles projectId={project.id} side="results" onDisk={onDisk} />
        </Section>
      </Sheet>
    </>
  );
}

/** What stands in the place of the rows. There can be results that do not fit. */
function sayNone(total: number | undefined, unknown: boolean): string {
  if (total !== undefined) return total === 0 ? "No result yet." : "No result fits.";
  return unknown
    ? "The server is older than this page. The results stand here once it is as new."
    : "The results are loading.";
}
