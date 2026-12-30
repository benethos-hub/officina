import type { Project } from "../api/types";
import { Buttons, DownloadButton } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { downloadAddress } from "../live/projects";

/** The way to take a project along as one archive. */
export function DownloadCard({ project }: { project: Project }) {
  return (
    <Card title="Download">
      {project.files_at === "disk" ? (
        <p>
          The files of this project lie on a disk of the workers. The server does not have
          them, so it makes no archive.
        </p>
      ) : (
        <>
          <p>
            You get a ZIP archive with the newest version of each attachment and each result,
            the description, the links, the names of the folders and the instructions. The
            repository and the memory are not in it.
          </p>
          <Buttons>
            <DownloadButton href={downloadAddress(project.id)} what="the project" />
          </Buttons>
        </>
      )}
    </Card>
  );
}
