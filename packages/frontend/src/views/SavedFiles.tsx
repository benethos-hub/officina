import type { ProjectFile } from "../api/types";
import { Link } from "../blocks/Link";
import { contentAddress } from "../live/files";
import { resultsAddress } from "./address";
import { saySize } from "./size";
import "./files.css";

interface Props {
  /** What the list holds, for a screen reader. */
  label: string;
  /** The project of the files. */
  projectId: string;
  /** Every version that was saved, in the order they came. */
  files: ProjectFile[];
}

/** The files that the agents of a run saved. A name is the download of that version. */
export function SavedFiles({ label, projectId, files }: Props) {
  return (
    <div className="saved">
      <p>
        Saved in the <Link href={resultsAddress(projectId)}>results</Link> of the project
      </p>
      <ul aria-label={label}>
        {files.map((file) => (
          <li key={`${file.name} ${String(file.version)}`}>
            <Link href={contentAddress(projectId, file)} download>
              {file.name}
            </Link>
            <small>
              {file.version > 1 && `version ${String(file.version)}, `}
              {saySize(file.size)}
            </small>
          </li>
        ))}
      </ul>
    </div>
  );
}
