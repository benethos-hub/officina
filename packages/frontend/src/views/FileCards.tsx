import { useState } from "react";
import type { ReactNode } from "react";

import type { ProjectFile } from "../api/types";
import { DownloadButton } from "../blocks/Button";
import { useComesNear } from "../blocks/comesNear";
import { Exhibit, Exhibits, PictureLook, SignLook, TextLook } from "../blocks/Exhibit";
import { Fold } from "../blocks/Fold";
import { Link } from "../blocks/Link";
import { useBeginning } from "../live/beginning";
import { addressesOf } from "../live/files";
import type { FileAddresses, ShownFile } from "../live/files";
import { sayAbout } from "./aboutFile";
import { threadAddress } from "./address";
import { lookOf } from "./fileKind";
import { Preview } from "./Preview";
import { PreviewButton } from "./PreviewButton";
import { newestOfEach } from "./savedLast";
import { SavedFiles } from "./SavedFiles";
import { SignOfFile } from "./SignOfFile";
import { TextOfFile } from "./TextOfFile";
import "./files.css";

/** How many files have a card. The older ones stand in a list that unfolds. */
const MOST = 4;
/** How much of a text is loaded for its card, in bytes. */
const OF_TEXT = 4_000;

interface Props {
  /** What the cards show, for a screen reader. */
  label: string;
  /** The project of the files. A run without one has no files. */
  projectId: string | null;
  /** Every version that was saved. */
  files: ProjectFile[];
  /** The files lie on a disk of the workers, so the server hands none out. */
  onDisk: boolean;
  /** Name the thread that saved a file. On its own page that is known. */
  withThread?: boolean;
}

/** The files that agents saved, each as a card with the newest of its versions. */
export function FileCards({ label, projectId, files, onDisk, withThread = false }: Props) {
  const each = newestOfEach(files);
  const shown = each.slice(-MOST);
  const older = each.slice(0, -MOST);
  const handedOut = projectId !== null && !onDisk ? projectId : null;
  const hasLook = ({ kind }: ProjectFile) => handedOut !== null && lookOf(kind) !== null;
  const groups = [shown.filter(hasLook), shown.filter((file) => !hasLook(file))];
  return (
    <div className="filecards" role="group" aria-label={label}>
      {groups.map(
        (group, at) =>
          group.length > 0 && (
            <Exhibits key={at}>
              {group.map((file) => (
                <FileCard
                  key={file.name}
                  file={file}
                  at={handedOut === null ? null : addressesOf(handedOut, file)}
                  from={withThread ? fromThread(file) : undefined}
                  behind="on the disk of the project"
                />
              ))}
            </Exhibits>
          ),
      )}
      {older.length > 0 && (
        <Fold summary={`${String(older.length)} more ${older.length === 1 ? "file" : "files"}`}>
          <SavedFiles
            label={`More ${label.toLowerCase()}`}
            projectId={projectId}
            files={older}
            onDisk={onDisk}
          />
        </Fold>
      )}
    </div>
  );
}

/** The thread that saved a file. The coordinator saves without one. */
function fromThread(file: ProjectFile): ReactNode {
  const ofThread = file.by_coordinator !== true ? file.thread_id : null;
  if (ofThread === null) return undefined;
  return (
    <>
      From the thread <Link href={threadAddress(ofThread)}>{file.thread}</Link>
    </>
  );
}

interface CardProps {
  file: ShownFile;
  /** Where the server hands the file out, or null when it does not. */
  at: FileAddresses | null;
  /** Who saved it, where the page does not say that already. */
  from?: ReactNode;
  /** Words behind the line about a file that is not handed out. */
  behind?: string;
}

/** One file as a card, with its look, the preview and the download. */
export function FileCard({ file, at, from, behind }: CardProps) {
  const [isOpen, setOpen] = useState(false);
  const { name, kind } = file;
  const card = { name, from, sign: <SignOfFile file={file} /> };
  if (at === null) {
    return <Exhibit {...card} about={sayAbout(file, { behind })} />;
  }
  const open = () => {
    setOpen(true);
  };
  return (
    <>
      <Exhibit
        {...card}
        about={sayAbout(file)}
        look={
          lookOf(kind) === null ? undefined : (
            <LookOf file={file} address={at.look} />
          )
        }
        open={open}
        tools={
          <>
            <PreviewButton file={file} open={open} />
            <DownloadButton href={at.content} what={name} />
          </>
        }
      />
      {isOpen && (
        <Preview
          file={file}
          at={at}
          close={() => {
            setOpen(false);
          }}
        />
      )}
    </>
  );
}

interface LookProps {
  file: ShownFile;
  address: string;
}

function LookOf({ file, address }: LookProps) {
  if (lookOf(file.kind) !== "picture") return <BeginningOf file={file} address={address} />;
  return <PictureLook address={address} instead={<SignOfFile file={file} />} />;
}

/** The first lines of a text. They are loaded when the card comes near. */
function BeginningOf({ file, address }: LookProps) {
  const [part, near] = useComesNear<HTMLDivElement>();
  const { beginning, failed } = useBeginning(near ? address : null, OF_TEXT);
  if (failed) {
    return (
      <SignLook>
        <SignOfFile file={file} />
      </SignLook>
    );
  }
  return (
    <TextLook ref={part}>
      {beginning !== null && <TextOfFile kind={file.kind} text={beginning.text} />}
    </TextLook>
  );
}
