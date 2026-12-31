import { useState } from "react";

import { DAYS_TO_COME_BACK, bringBack, removeForGood } from "../api/removedFiles";
import type { RemovedFile } from "../api/removedFiles";
import type { FileSide } from "../api/types";
import { Button } from "../blocks/Button";
import { SearchField } from "../blocks/Filters";
import { Fold } from "../blocks/Fold";
import { LongList, useSoFar } from "../blocks/LongList";
import { None } from "../blocks/Page";
import { Entry, Rows } from "../blocks/Rows";
import { useRemovedFiles } from "../live/removedFiles";
import { sayKind } from "./fileKind";
import { NewName } from "./NewName";
import { usePersons } from "./persons";
import type { Persons } from "./persons";
import { Removing } from "./Removing";
import { useSending } from "./sending";
import { saySize } from "./size";
import { Time } from "./Time";
import "./files.css";

interface Props {
  projectId: string;
  side: FileSide;
  /** The files lie on a disk of the workers. The list alone changes there. */
  onDisk: boolean;
}

/** What was removed on a page of files and can still come back. Nothing while there is none. */
export function RemovedFiles({ projectId, side, onDisk }: Props) {
  const [words, setWords] = useState("");
  const text = words.trim();
  const soFar = useSoFar({ filter: `${side} ${text}` });
  const { data: page } = useRemovedFiles(projectId, side, text, soFar.most);
  if (page === null || (page.total === 0 && words === "")) return null;
  const { files, total } = page;
  return (
    <div className="removed">
      <Fold summary="Removed files">
        <p className="hint onpage">
          {onDisk
            ? `What was taken out of the list can come back for ${String(DAYS_TO_COME_BACK)} days. The files themselves stay on the disk.`
            : `A removed file can come back with all its versions for ${String(DAYS_TO_COME_BACK)} days. Until then it takes room among the files of the project.`}
        </p>
        <SearchField label="Find a removed file" words={words} change={setWords} />
        {files.length === 0 ? (
          <None>No removed file fits.</None>
        ) : (
          <LongList soFar={soFar} shown={files.length} of={total}>
            <Rows label="Removed files">
              {files.map((file) => (
                <RemovedEntry key={file.id} projectId={projectId} file={file} onDisk={onDisk} />
              ))}
            </Rows>
          </LongList>
        )}
      </Fold>
    </div>
  );
}

interface EntryProps {
  projectId: string;
  file: RemovedFile;
  onDisk: boolean;
}

/** One removed file, with the way back and the way to remove it for good. */
function RemovedEntry({ projectId, file, onDisk }: EntryProps) {
  const [open, setOpen] = useState<"naming" | "removing" | null>(null);
  const { sending, failed, send } = useSending();
  const persons = usePersons();
  const { id, name } = file;
  // The name of a file on a disk is the one it has there, so it comes back under that alone.
  const needsName = file.name_taken && !onDisk;
  const close = () => {
    setOpen(null);
  };

  function back() {
    if (needsName) {
      setOpen(open === "naming" ? null : "naming");
      return;
    }
    close();
    void send(() => bringBack(projectId, id));
  }

  return (
    <Entry
      title={<span className="filename">{name}</span>}
      about={
        <>
          {sayWhat(file, persons)} <Time value={file.removed_at} />, gone for good{" "}
          <Time value={file.gone_at} />
        </>
      }
      when={saySize(file.size)}
      tools={
        <>
          <Button
            small
            disabled={sending}
            aria-label={`Bring ${name} back`}
            aria-expanded={needsName ? open === "naming" : undefined}
            onClick={back}
          >
            Bring back
          </Button>
          <Button
            small
            aria-label={`Remove ${name} for good`}
            aria-expanded={open === "removing"}
            onClick={() => {
              setOpen(open === "removing" ? null : "removing");
            }}
          >
            Remove for good
          </Button>
        </>
      }
    >
      {open === "naming" ? (
        <NewName
          name={name}
          send={(given) => bringBack(projectId, id, given)}
          cancel={close}
        />
      ) : open === "removing" ? (
        <Removing
          question={`${onDisk ? `Take ${name} out for good? The file stays on the disk.` : `Remove ${name} for good${wordsOnVersions(file.versions)}?`} Nobody can take that back.`}
          button={onDisk ? "Take it out for good" : "Remove it for good"}
          remove={() => removeForGood(projectId, id)}
          keep={close}
        />
      ) : failed !== null ? (
        <p role="alert">{failed}</p>
      ) : undefined}
    </Entry>
  );
}

/** The first words on a file, up to the time: "3 versions, CSV table, removed by you". */
function sayWhat(file: RemovedFile, persons: Persons): string {
  const { versions, kind } = file;
  const words = [
    versions > 1 ? `${String(versions)} versions` : null,
    sayKind(kind),
    `removed${byWhom(file, persons)}`,
  ];
  const said = words.filter((word) => word !== null).join(", ");
  return said.charAt(0).toUpperCase() + said.slice(1);
}

/** Who removed it. The server knows nobody for a file that went before it stored that. */
function byWhom({ removed_by: by, removed_by_user: user }: RemovedFile, { inside }: Persons) {
  if (by === "coordinator") return " by the coordinator";
  return by === "person" ? ` by ${inside(user)}` : "";
}

function wordsOnVersions(versions: number): string {
  return versions > 1 ? `, with all its ${String(versions)} versions` : "";
}
