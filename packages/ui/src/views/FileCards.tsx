import type { ReactNode } from "react";

import type { ProjectFile } from "../api/types";
import { DownloadButton } from "../blocks/Button";
import { useComesNear } from "../blocks/comesNear";
import { Exhibit, Exhibits, PictureLook, SignLook, TextLook } from "../blocks/Exhibit";
import { Fold } from "../blocks/Fold";
import { LetterSign } from "../blocks/LetterSign";
import { Link } from "../blocks/Link";
import { useBeginning } from "../live/beginning";
import { contentAddress, lookAddress } from "../live/files";
import { threadAddress } from "./address";
import { colourOf, lookOf, sayKind } from "./fileKind";
import { endingOf } from "./fileName";
import { Formatted } from "./Formatted";
import { newestOfEach } from "./savedLast";
import { SavedFiles } from "./SavedFiles";
import { saySize } from "./size";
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
                  projectId={handedOut}
                  file={file}
                  withThread={withThread}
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

interface CardProps {
  /** The project that hands the file out, or null when it lies on a disk. */
  projectId: string | null;
  file: ProjectFile;
  withThread: boolean;
}

function FileCard({ projectId, file, withThread }: CardProps) {
  const { name, kind } = file;
  const sign = <LetterSign letters={endingOf(name).toUpperCase()} colour={colourOf(kind)} />;
  const ofThread = withThread && file.thread_id !== null && file.by_coordinator !== true;
  return (
    <Exhibit
      name={name}
      about={sayAbout(file, projectId === null)}
      from={
        ofThread && file.thread_id !== null ? (
          <>
            From the thread <Link href={threadAddress(file.thread_id)}>{file.thread}</Link>
          </>
        ) : undefined
      }
      sign={sign}
      look={
        projectId !== null && lookOf(kind) !== null ? (
          <LookOf file={file} address={lookAddress(projectId, file)} sign={sign} />
        ) : undefined
      }
      tools={
        projectId !== null ? (
          <DownloadButton href={contentAddress(projectId, file)} what={name} />
        ) : undefined
      }
    />
  );
}

/** The line below the name: "Word document, 43 kB, version 2". */
function sayAbout(file: ProjectFile, onDisk: boolean): string {
  const words = [
    sayKind(file.kind),
    saySize(file.size),
    file.version > 1 ? `version ${String(file.version)}` : null,
    onDisk ? "on the disk of the project" : null,
  ];
  const said = words.filter((word) => word !== null).join(", ");
  return said.charAt(0).toUpperCase() + said.slice(1);
}

interface LookProps {
  file: ProjectFile;
  address: string;
  /** What stands there when nothing can be shown. */
  sign: ReactNode;
}

function LookOf({ file, address, sign }: LookProps) {
  if (lookOf(file.kind) === "picture") {
    return <PictureLook address={address} instead={sign} />;
  }
  const isMarkdown = file.kind === "text/markdown";
  return <BeginningOf address={address} sign={sign} isMarkdown={isMarkdown} />;
}

interface BeginningProps {
  address: string;
  sign: ReactNode;
  isMarkdown: boolean;
}

/** The first lines of a text. They are loaded when the card comes near. */
function BeginningOf({ address, sign, isMarkdown }: BeginningProps) {
  const [part, near] = useComesNear<HTMLDivElement>();
  const { beginning, failed } = useBeginning(near ? address : null, OF_TEXT);
  if (failed) return <SignLook>{sign}</SignLook>;
  return (
    <TextLook ref={part}>
      {beginning === null ? null : beginning.text.trim() === "" ? (
        <p className="none">The file is empty.</p>
      ) : isMarkdown ? (
        <Formatted text={beginning.text} ofFile />
      ) : (
        <pre>{beginning.text}</pre>
      )}
    </TextLook>
  );
}
