import type { Project, ProjectFile } from "../api/types";
import { holds } from "../blocks/Filters";
import { Link } from "../blocks/Link";
import { sideOf } from "../live/files";
import { AddFile } from "./AddFile";
import { AttachedPart } from "./AttachedPart";
import { FileEntry } from "./FileEntry";
import { resultsAddress } from "./address";

interface Props {
  project: Project;
  /** The files of both sides, or null while they load. */
  files: ProjectFile[] | null;
  /** The words that a person looks for. */
  words: string;
}

/** The files that a person gave the project. */
export function AttachedFiles({ project, files, words }: Props) {
  if (project.files_at === "disk") return <OnDisk projectId={project.id} words={words} />;
  const shown =
    files?.filter((file) => sideOf(file) === "attachments" && holds(file.name, words)) ?? [];
  return (
    <AttachedPart
      title="Files"
      hint="The agents of the project read these files and change none of them."
      adds={{
        what: "file",
        form: (close) => <AddFile projectId={project.id} files={files ?? []} close={close} />,
      }}
      count={shown.length}
      none={files === null ? "The files are loading." : "No file yet."}
      words={words}
    >
      {shown.map((file) => (
        <FileEntry key={file.name} projectId={project.id} file={file} onDisk={false} />
      ))}
    </AttachedPart>
  );
}

/** On a disk the server knows what agents saved. It does not see what a person put there. */
function OnDisk({ projectId, words }: { projectId: string; words: string }) {
  return (
    <AttachedPart
      title="Files"
      hint={
        <>
          The files of this project lie on a disk of the workers, in the folder of the project
          below their folder for files. You put a file there by hand, and the agents read it.
          This page does not see that folder. What agents saved there is among the{" "}
          <Link href={resultsAddress(projectId)}>results</Link>.
        </>
      }
      count={0}
      words={words}
    />
  );
}
