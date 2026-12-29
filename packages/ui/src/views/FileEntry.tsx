import { useState } from "react";

import type { ProjectFile } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Link } from "../blocks/Link";
import { Entry } from "../blocks/Rows";
import { contentAddress, removeFile, useVersions } from "../live/files";
import { runAddress, threadAddress } from "./address";
import { useSending } from "./sending";
import { saySize } from "./size";
import { Time } from "./Time";
import "./files.css";

interface Props {
  projectId: string;
  /** The newest version of the file. */
  file: ProjectFile;
  /** The files lie on a disk of the workers, so the server hands none out. */
  onDisk: boolean;
}

type Open = "versions" | "removing" | null;

/** One file in the list of a project, with the ways to its versions and to remove it. */
export function FileEntry({ projectId, file, onDisk }: Props) {
  const [open, setOpen] = useState<Open>(null);
  const flip = (one: Open) => {
    setOpen(open === one ? null : one);
  };
  return (
    <Entry
      title={<FileName projectId={projectId} file={file} onDisk={onDisk} />}
      about={
        <>
          {file.version > 1 && `Version ${String(file.version)}, `}
          {file.kind}, saved <Time value={file.saved_at} /> by <SavedBy file={file} />
        </>
      }
      when={saySize(file.size)}
      tools={
        <>
          {file.version > 1 && (
            <Button
              small
              aria-expanded={open === "versions"}
              onClick={() => {
                flip("versions");
              }}
            >
              All versions
            </Button>
          )}
          <Button
            small
            aria-expanded={open === "removing"}
            onClick={() => {
              flip("removing");
            }}
          >
            Remove
          </Button>
        </>
      }
    >
      {open === "versions" ? (
        <Versions projectId={projectId} name={file.name} onDisk={onDisk} />
      ) : open === "removing" ? (
        <Remove
          projectId={projectId}
          file={file}
          onDisk={onDisk}
          keep={() => {
            setOpen(null);
          }}
        />
      ) : undefined}
    </Entry>
  );
}

/** The name of a file. It is the download where the server has the file. */
function FileName({ projectId, file, onDisk }: Props) {
  if (onDisk) return <span className="filename">{file.name}</span>;
  return (
    <Link href={contentAddress(projectId, file)} download>
      {file.name}
    </Link>
  );
}

/** Who saved a version: a person, or an agent of a thread or of a run. */
export function SavedBy({ file }: { file: ProjectFile }) {
  if (file.thread_id !== null) {
    return (
      <>
        the thread <Link href={threadAddress(file.thread_id)}>{file.thread}</Link>
      </>
    );
  }
  if (file.run_id !== null) {
    return (
      <>
        an agent of <Link href={runAddress(file.run_id)}>a run</Link>
      </>
    );
  }
  return <>a person</>;
}

interface VersionsProps {
  projectId: string;
  name: string;
  onDisk: boolean;
}

/** Every version of a file, the newest first. They are loaded when a person asks. */
function Versions({ projectId, name, onDisk }: VersionsProps) {
  const versions = useVersions(projectId, name);
  if (versions === null) return <p className="none">The versions are loading.</p>;
  return (
    <ul className="versions" aria-label={`Versions of ${name}`}>
      {versions.map((one) => (
        <li key={one.version}>
          {onDisk ? (
            <span>Version {one.version}</span>
          ) : (
            <Link href={contentAddress(projectId, one)} download>
              Version {one.version}
            </Link>
          )}
          <small>
            {saySize(one.size)}, saved <Time value={one.saved_at} /> by{" "}
            <SavedBy file={one} />
          </small>
        </li>
      ))}
    </ul>
  );
}

interface RemoveProps extends Props {
  keep: () => void;
}

/** The question before a file goes. It goes with all its versions. */
function Remove({ projectId, file, onDisk, keep }: RemoveProps) {
  const { sending, failed, send } = useSending();
  return (
    <div className="asking">
      <p>
        {onDisk
          ? `Take ${file.name} out of the list? The file stays on the disk.`
          : `Remove ${file.name}${wordsOnVersions(file.version)}? Nobody can take that back.`}
      </p>
      <Buttons>
        <Button
          look="risk"
          disabled={sending}
          onClick={() => {
            void send(() => removeFile(projectId, file.name));
          }}
        >
          {onDisk ? "Take it out" : "Remove the file"}
        </Button>
        <Button onClick={keep}>Keep it</Button>
      </Buttons>
      {failed !== null && <p role="alert">{failed}</p>}
    </div>
  );
}

function wordsOnVersions(newest: number): string {
  return newest > 1 ? ` with all its ${String(newest)} versions` : "";
}
