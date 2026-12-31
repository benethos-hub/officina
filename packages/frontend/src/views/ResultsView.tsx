import { useState } from "react";
import type { ReactNode } from "react";

import type { Project } from "../api/types";
import { DownloadButton } from "../blocks/Button";
import { SearchField } from "../blocks/Filters";
import { LongList, useSoFar } from "../blocks/LongList";
import { None, Page, Section, Sheet, Tools } from "../blocks/Page";
import { Rows } from "../blocks/Rows";
import { Tabs } from "../blocks/Tabs";
import { countOf, useFilePage } from "../live/files";
import { downloadOfResultsAddress, useProject } from "../live/projects";
import { useComesBack } from "../live/removedFiles";
import { OF_RESULTS, resultsAddress } from "./address";
import type { PartOfResults } from "./address";
import { sayCopies } from "./copies";
import { FileEntry } from "./FileEntry";
import { ALL_FILES, FileFilters } from "./FileFilters";
import { ProjectHead } from "./ProjectHead";
import { RemovedFiles } from "./RemovedFiles";
import { RepositoryFiles } from "./RepositoryFiles";
import { Unknown } from "./Unknown";

/** The tab of each part, and the name of its page in the tab of the browser. */
const WORDS = {
  files: { tab: "Files", icon: "files", page: "Results" },
  repository: { tab: "Repository", icon: "repository", page: "Repository" },
} as const;

interface Props {
  projectId: string;
  /** The part that the address names. */
  part: PartOfResults;
}

/**
 * What came out of a project: the files that its agents saved, with every version, and its
 * repository in a small way. A row of tabs leads to the two.
 */
export function ResultsView({ projectId, part }: Props) {
  const { data: project, unknown } = useProject(projectId);
  if (unknown) return <Unknown what="project" />;
  if (project === null) return null;
  const { id, name } = project;
  // On a disk of the workers the server packs no repository, so there is none to show.
  const hasRepository =
    (project.repository !== null || project.makes_repository) &&
    project.files_at !== "disk";
  // Without a repository the row has one tab, and each address shows the saved files.
  const parts = OF_RESULTS.filter((one) => one === "files" || hasRepository);
  const shown = hasRepository ? part : "files";
  // Each part knows what it has to download, so it draws the head with that button.
  const head = (download: ReactNode) => (
    <ProjectHead
      project={project}
      open="results"
      part={{
        name: WORDS[shown].page,
        tabs: (
          <Tabs
            label={`Results of ${name}`}
            tabs={parts.map((one) => ({
              label: WORDS[one].tab,
              address: resultsAddress(id, one),
              icon: WORDS[one].icon,
            }))}
            open={resultsAddress(id, shown)}
          />
        ),
      }}
    >
      {download}
    </ProjectHead>
  );
  return (
    <Page>
      {shown === "files" ? (
        <Results project={project} head={head} />
      ) : (
        <RepositoryFiles project={project} head={head} />
      )}
    </Page>
  );
}

interface PartProps {
  project: Project;
  /** The head of the page, with the button that downloads what the part shows. */
  head: (download: ReactNode) => ReactNode;
}

function Results({ project, head }: PartProps) {
  const [words, setWords] = useState("");
  const [picked, setPicked] = useState(ALL_FILES);
  const filter = { ...picked, text: words.trim() };
  const soFar = useSoFar({ filter: JSON.stringify(filter) });
  const { data: page, unknown } = useFilePage(
    project.id,
    "results",
    filter,
    soFar.most,
  );
  const comesBack = useComesBack(project.id);
  const files = page?.files ?? [];
  // On a disk the server keeps the list alone. It takes no file and hands none out.
  const onDisk = project.files_at === "disk";
  return (
    <>
      {head(
        // The server makes no archive of files on a disk, and an archive of nothing helps nobody.
        !onDisk && page !== null && page.total > 0 && (
          <DownloadButton
            named
            href={downloadOfResultsAddress(project.id)}
            what="all results"
          />
        ),
      )}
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
            <LongList
              soFar={soFar}
              shown={files.length}
              of={countOf(page, picked.group)}
            >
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
  if (total !== undefined)
    return total === 0 ? "No result yet." : "No result fits.";
  return unknown
    ? "The server is older than this page. The results stand here once it is as new."
    : "The results are loading.";
}
