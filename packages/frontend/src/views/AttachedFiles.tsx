import { useState } from "react";

import { Link } from "../blocks/Link";
import { useSoFar } from "../blocks/LongList";
import { Section, Sheet } from "../blocks/Page";
import { countOf, useFilePage } from "../live/files";
import { useComesBack } from "../live/removedFiles";
import { AddFile } from "./AddFile";
import { AttachedPart } from "./AttachedPart";
import type { Shared } from "./AttachedPart";
import { FileEntry } from "./FileEntry";
import { ALL_FILES, FileFilters } from "./FileFilters";
import { RemovedFiles } from "./RemovedFiles";
import { resultsAddress } from "./address";

/** The files that a person gave the project. */
export function AttachedFiles({ shared }: { shared: Shared }) {
  const { projectId, words, close } = shared;
  const [picked, setPicked] = useState(ALL_FILES);
  const filter = { ...picked, text: words.trim() };
  const soFar = useSoFar({ filter: JSON.stringify(filter) });
  const { data: page, unknown } = useFilePage(projectId, "attachments", filter, soFar.most);
  const comesBack = useComesBack(projectId);
  return (
    <AttachedPart
      part="files"
      shared={shared}
      hint="The agents of the project read these files and change none of them."
      count={page?.total}
      unknown={unknown}
      filters={page !== null && <FileFilters picked={picked} pick={setPicked} page={page} />}
      long={page === null ? undefined : { soFar, of: countOf(page, picked.group) }}
      form={<AddFile projectId={projectId} close={close} />}
      below={<RemovedFiles projectId={projectId} side="attachments" onDisk={false} />}
    >
      {(page?.files ?? []).map((file) => (
        <FileEntry
          key={file.name}
          projectId={projectId}
          file={file}
          onDisk={false}
          comesBack={comesBack}
        />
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
