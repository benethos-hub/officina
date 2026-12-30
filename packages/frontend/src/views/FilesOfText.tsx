import type { FileOfText } from "../api/ahead";
import { Exhibits } from "../blocks/Exhibit";
import { addressesOfText } from "../live/textFiles";
import { FileCard } from "./FileCards";
import "./files.css";

/** The files that went with a text, each as a card with its look and the download. */
export function FilesOfText({ files }: { files: FileOfText[] }) {
  if (files.length === 0) return null;
  return (
    <div className="filecards" role="group" aria-label="Files that went with the text">
      <Exhibits>
        {files.map((file) => (
          <FileCard
            key={file.id}
            file={file}
            at={addressesOfText(file)}
            from={file.named_before == null ? undefined : `Named ${file.named_before} in the chat`}
          />
        ))}
      </Exhibits>
    </div>
  );
}
