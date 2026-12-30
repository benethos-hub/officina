import type { ReactNode } from "react";

import type { ProjectFile } from "../api/types";
import { DownloadButton } from "../blocks/Button";
import {
  LargePages,
  LargePicture,
  LargeText,
  NotShown,
  OpenExhibit,
} from "../blocks/OpenExhibit";
import { useBeginning } from "../live/beginning";
import { contentAddress, lookAddress } from "../live/files";
import { useOwnAddress } from "../live/ownAddress";
import { sayAbout } from "./aboutFile";
import { previewOf } from "./fileKind";
import { SignOfFile } from "./SignOfFile";
import { saySize } from "./size";
import { TextOfFile } from "./TextOfFile";

/** How much of a text a window shows, in bytes. */
const OF_TEXT = 200_000;

interface Props {
  projectId: string;
  /** The version that is shown. */
  file: ProjectFile;
  /** Say the version also when it is the first one. */
  everyVersion?: boolean;
  close: () => void;
}

/** A version of a file in a window above the page. */
export function Preview({ projectId, file, everyVersion = false, close }: Props) {
  const { name, kind, size } = file;
  const shows = previewOf(kind);
  const address = lookAddress(projectId, file);
  const { beginning, failed } = useBeginning(shows === "text" ? address : null, OF_TEXT);
  const isPart = beginning !== null && !beginning.whole;
  const instead = (
    <NotShown sign={<SignOfFile file={file} />}>
      This page cannot show the file. Load it down to open it.
    </NotShown>
  );
  return (
    <OpenExhibit
      name={name}
      about={sayAbout(file, { everyVersion })}
      sign={<SignOfFile file={file} />}
      tools={<DownloadButton href={contentAddress(projectId, file)} what={name} />}
      hint={
        isPart
          ? `This is the beginning, ${saySize(OF_TEXT)} of ${saySize(size)}. Load the file down for the rest.`
          : undefined
      }
      fills={shows !== "text"}
      close={close}
    >
      {shows === "picture" ? (
        <LargePicture
          address={address}
          words={name}
          scales={kind === "image/svg+xml"}
          instead={instead}
        />
      ) : shows === "pages" ? (
        <Pages address={address} name={name} instead={instead} />
      ) : failed ? (
        instead
      ) : (
        <LargeText>
          {beginning === null ? (
            <p className="none">The file is loading.</p>
          ) : (
            <TextOfFile kind={kind} text={beginning.text} />
          )}
        </LargeText>
      )}
    </OpenExhibit>
  );
}

interface PagesProps {
  address: string;
  name: string;
  /** What stands there when the file could not be loaded. */
  instead: ReactNode;
}

/** A PDF in the viewer of the browser. The server hands it out as a download alone. */
function Pages({ address, name, instead }: PagesProps) {
  const own = useOwnAddress(address, "application/pdf");
  if (own === null) return <>{instead}</>;
  if (own !== undefined) return <LargePages address={own} title={name} />;
  return (
    <LargeText>
      <p className="none">The file is loading.</p>
    </LargeText>
  );
}
