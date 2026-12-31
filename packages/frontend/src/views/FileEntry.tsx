import { useState } from "react";

import { DAYS_TO_COME_BACK } from "../api/removedFiles";
import type { ProjectFile } from "../api/types";
import { Button, DownloadButton } from "../blocks/Button";
import { Link } from "../blocks/Link";
import { Entry } from "../blocks/Rows";
import { addressesOf, contentAddress, removeFile, sideOf, useVersions } from "../live/files";
import { runAddress, threadAddress } from "./address";
import { sayWhatStays } from "./copies";
import { previewOf, sayKind } from "./fileKind";
import { showHidden } from "./hidden";
import { NewVersion } from "./NewVersion";
import { usePersons } from "./persons";
import { Preview } from "./Preview";
import { PreviewButton } from "./PreviewButton";
import { Removing } from "./Removing";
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

interface EntryProps extends Props {
  /** A removed file can come back for some days. */
  comesBack: boolean;
}

type Open = "adding" | "versions" | "removing" | null;

/** One file in a list of a project, with its preview, its versions and the way to remove it. */
export function FileEntry({ projectId, file, onDisk, comesBack }: EntryProps) {
  const [open, setOpen] = useState<Open>(null);
  // The version that a person looks at in a window.
  const [shown, setShown] = useState<ProjectFile | null>(null);
  const flip = (one: Open) => {
    setOpen(open === one ? null : one);
  };
  const close = () => {
    setOpen(null);
  };
  const entry = (
    <Entry
      title={<FileName projectId={projectId} file={file} onDisk={onDisk} />}
      about={
        <>
          {beginOf(file)} <Time value={file.saved_at} />
          <Who file={file} />
          <Copied file={file} />
        </>
      }
      when={saySize(file.size)}
      tools={
        <>
          {!onDisk && <ToLook projectId={projectId} file={file} what={file.name} show={setShown} />}
          {file.version > 1 && (
            <Button
              small
              aria-label={`All versions of ${file.name}`}
              aria-expanded={open === "versions"}
              onClick={() => {
                flip("versions");
              }}
            >
              All versions
            </Button>
          )}
          {!onDisk && (
            <Button
              small
              aria-label={`New version of ${file.name}`}
              aria-expanded={open === "adding"}
              onClick={() => {
                flip("adding");
              }}
            >
              New version
            </Button>
          )}
          <Button
            small
            aria-label={`Remove ${file.name}`}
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
      {open === "adding" ? (
        <NewVersion projectId={projectId} file={file} close={close} />
      ) : open === "versions" ? (
        <Versions projectId={projectId} name={file.name} onDisk={onDisk} show={setShown} />
      ) : open === "removing" ? (
        <Removing
          question={questionOn(file, onDisk, comesBack)}
          button={onDisk ? "Take it out" : "Remove the file"}
          remove={() => removeFile(projectId, file.name)}
          keep={close}
        />
      ) : undefined}
    </Entry>
  );
  return (
    <>
      {entry}
      {shown !== null && (
        <Preview
          file={shown}
          at={addressesOf(projectId, shown)}
          everyVersion={file.version > 1}
          close={() => {
            setShown(null);
          }}
        />
      )}
    </>
  );
}

/** Says in a line of its own that a version is a copy, and of what. */
function Copied({ file }: { file: ProjectFile }) {
  const path = file.copy_of ?? null;
  if (path === null) return null;
  return (
    <span className="copied">
      A copy of <code className="branch">{showHidden(path)}</code> in the repository
    </span>
  );
}

/** The first words on a file, up to the time: "Version 3, CSV table, saved". */
function beginOf(file: ProjectFile): string {
  const words = [
    file.version > 1 ? `version ${String(file.version)}` : null,
    sayKind(file.kind),
    "saved",
  ];
  const said = words.filter((word) => word !== null).join(", ");
  return said.charAt(0).toUpperCase() + said.slice(1);
}

interface ToLookProps {
  projectId: string;
  file: ProjectFile;
  /** What the button is for, as a screen reader says it. */
  what: string;
  /** Open the preview. */
  show: (file: ProjectFile) => void;
}

/** The way to look at a version: its preview, or its download when no page can show it. */
function ToLook({ projectId, file, what, show }: ToLookProps) {
  if (previewOf(file.kind) === null) {
    return <DownloadButton href={contentAddress(projectId, file)} what={what} />;
  }
  return (
    <PreviewButton
      file={file}
      what={what}
      open={() => {
        show(file);
      }}
    />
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

/**
 * Who saved a version. An attachment is from a person unless the coordinator saved it. So
 * nothing is said of one whose user is not known.
 */
function Who({ file }: { file: ProjectFile }) {
  if (sideOf(file) === "attachments" && file.by_coordinator !== true && file.by_user == null) return null;
  return (
    <>
      {" "}
      by <SavedBy file={file} />
    </>
  );
}

/** Who saved it: a person, the coordinator, or an agent of a thread or of a run. */
function SavedBy({ file }: { file: ProjectFile }) {
  const { inside } = usePersons();
  if (file.by_coordinator === true && file.run_id !== null) {
    return (
      <>
        the coordinator in <Link href={runAddress(file.run_id)}>a run</Link>
      </>
    );
  }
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
  return inside(file.by_user);
}

interface VersionsProps {
  projectId: string;
  name: string;
  onDisk: boolean;
  /** Open the preview of a version. */
  show: (version: ProjectFile) => void;
}

/** Every version of a file, the newest first. They are loaded when a person asks. */
function Versions({ projectId, name, onDisk, show }: VersionsProps) {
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
            {saySize(one.size)}, saved <Time value={one.saved_at} />
            <Who file={one} />
            <Copied file={one} />
          </small>
          {!onDisk && (
            <ToLook
              projectId={projectId}
              file={one}
              what={`version ${String(one.version)} of ${name}`}
              show={show}
            />
          )}
        </li>
      ))}
    </ul>
  );
}

/** A file goes with all its versions. */
function wordsOnVersions(newest: number): string {
  return newest > 1 ? ` with all its ${String(newest)} versions` : "";
}

/** The question before a file goes, with what a person can do about it later. */
function questionOn(file: ProjectFile, onDisk: boolean, comesBack: boolean): string {
  const days = `for ${String(DAYS_TO_COME_BACK)} days.`;
  if (onDisk) {
    const back = comesBack ? ` It can come back to the list ${days}` : "";
    return `Take ${file.name} out of the list? The file stays on the disk.${back}`;
  }
  const back = comesBack ? `You can bring it back ${days}` : "Nobody can take that back.";
  return `Remove ${file.name}${wordsOnVersions(file.version)}? ${back}${sayWhatStays(file)}`;
}
