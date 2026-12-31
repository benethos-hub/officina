import { useState } from "react";

import type { Project } from "../api/types";
import { Buttons, DownloadButton } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { downloadAddress } from "../live/projects";
import { useRepositoryPack } from "../live/repositoryPack";
import { RepositoryPack } from "./RepositoryPack";

/** The way to take a project along as one archive. */
export function DownloadCard({ project }: { project: Project }) {
  const [asked, setAsked] = useState(0);
  const onDisk = project.files_at === "disk";
  const hasRepository = project.repository !== null || project.makes_repository;
  const said = useRepositoryPack(onDisk || !hasRepository ? null : project.id, asked);
  const download = <DownloadButton href={downloadAddress(project.id)} what="the project" />;
  return (
    <Card title="Download">
      {onDisk ? (
        <p>
          The files of this project lie on a disk of the workers. The server does not have
          them, so it makes no archive.
        </p>
      ) : (
        <>
          <p>
            You get a ZIP archive with the newest version of each attachment and each result,
            the description, the links, the names of the folders, the instructions and the
            memory with the notes of the coordinator. It holds what happened in the threads
            and in the console too. What has the form of a password or a key is struck there.
            {hasRepository && said === null && " The repository is not in it."}
          </p>
          {said === null ? (
            <Buttons>{download}</Buttons>
          ) : (
            <RepositoryPack
              project={project}
              pack={said.pack}
              asked={() => {
                setAsked((before) => before + 1);
              }}
            >
              {download}
            </RepositoryPack>
          )}
        </>
      )}
    </Card>
  );
}
