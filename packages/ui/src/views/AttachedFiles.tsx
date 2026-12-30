import type { ProjectFile } from "../api/types";
import { Link } from "../blocks/Link";
import { AddFile } from "./AddFile";
import { AttachedPart } from "./AttachedPart";
import type { PartProps } from "./AttachedPart";
import { FileEntry } from "./FileEntry";
import { resultsAddress } from "./address";

interface Props extends PartProps<ProjectFile> {
  /** The files lie on a disk of the workers. */
  onDisk: boolean;
}

/** The files that a person gave the project. `all` holds those of its agents too. */
export function AttachedFiles({ projectId, fitting, all, onDisk, ...rest }: Props) {
  if (onDisk) return <OnDisk projectId={projectId} />;
  const { searching, adding, close } = rest;
  return (
    <AttachedPart
      title="Files"
      hint="The agents of the project read these files and change none of them."
      form={
        adding && {
          title: "A new file",
          fields: <AddFile projectId={projectId} files={all} close={close} />,
        }
      }
      none={
        fitting === undefined
          ? "The files are loading."
          : searching
            ? "No file fits."
            : "No file yet."
      }
    >
      {fitting?.map((file) => (
        <FileEntry key={file.name} projectId={projectId} file={file} onDisk={false} />
      ))}
    </AttachedPart>
  );
}

/** On a disk the server knows what agents saved. It does not see what a person put there. */
function OnDisk({ projectId }: { projectId: string }) {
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
    />
  );
}
