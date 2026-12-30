import type { ProjectFile } from "../api/types";
import { Link } from "../blocks/Link";
import { Section, Sheet } from "../blocks/Page";
import { AddFile } from "./AddFile";
import { AttachedPart } from "./AttachedPart";
import type { Shared } from "./AttachedPart";
import { FileEntry } from "./FileEntry";
import { resultsAddress } from "./address";

interface Props {
  shared: Shared;
  /** The files that a person gave the project. Null while they load. */
  given: ProjectFile[] | null;
  /** Those of them that fit what a person looks for. */
  fitting: ProjectFile[] | undefined;
  /** The files of the agents too. A name stands once in a project. */
  all: ProjectFile[] | null;
}

/** The files that a person gave the project. */
export function AttachedFiles({ shared, given, fitting = [], all }: Props) {
  const { projectId, close } = shared;
  return (
    <AttachedPart
      part="files"
      shared={shared}
      hint="The agents of the project read these files and change none of them."
      count={given?.length}
      form={<AddFile projectId={projectId} files={all ?? []} close={close} />}
    >
      {fitting.map((file) => (
        <FileEntry key={file.name} projectId={projectId} file={file} onDisk={false} />
      ))}
    </AttachedPart>
  );
}

/** On a disk the server knows what agents saved. It does not see what a person put there. */
export function FilesOnDisk({ projectId }: { projectId: string }) {
  return (
    <Sheet slim>
      <Section title="Files" bare>
        <p className="hint onpage">
          The files of this project lie on a disk of the workers, in the folder of the project
          below their folder for files. You put a file there by hand, and the agents read it.
          This page does not see that folder. What agents saved there is among the{" "}
          <Link href={resultsAddress(projectId)}>results</Link>.
        </p>
      </Section>
    </Sheet>
  );
}
