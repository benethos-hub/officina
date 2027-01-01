import { useState } from "react";
import type { ReactNode } from "react";

import { Loading } from "../blocks/Loading";
import { askForPack, contentOfPackAddress, fileOfPackAddress } from "../api/repositoryPack";
import type {
  RepositoryFile,
  RepositoryPack as Pack,
  WantedState,
} from "../api/repositoryPack";
import type { Project } from "../api/types";
import { DownloadButton } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { Section, Sheet } from "../blocks/Page";
import { Tree, TreeFile, TreeFolder, TreeNote } from "../blocks/Tree";
import { MAX_FILE } from "../live/files";
import type { ShownFile } from "../live/files";
import { useFolderOfPack, useRepositoryPack } from "../live/repositoryPack";
import { previewOf } from "./fileKind";
import { showHidden } from "./hidden";
import { Preview } from "./Preview";
import { PreviewButton } from "./PreviewButton";
import { Contents, Held, Named } from "./RepositoryPack";
import { useSending } from "./sending";
import { saySize } from "./size";
import { StateChoice } from "./StateChoice";
import { Time } from "./Time";
import "./files.css";

interface Props {
  project: Project;
  /** The head of the page. What this part downloads stands in its card. */
  head: (download: ReactNode) => ReactNode;
}

/**
 * The repository of a project in a small way: the files of the state that a worker packed
 * last, as a tree. A person chooses the state. It shows no history.
 */
export function RepositoryFiles({ project, head }: Props) {
  const [asked, setAsked] = useState(0);
  const { data: said, unknown } = useRepositoryPack(project.id, asked);
  const { sending, failed, send } = useSending();
  const pack = said?.pack ?? null;
  const atWork = pack?.state === "waiting" || pack?.state === "packing";

  function begin(wanted: WantedState | null) {
    void send(async () => {
      await askForPack(project.id, wanted);
      setAsked((before) => before + 1);
    });
  }

  return (
    <>
      {head(null)}
      <Sheet slim>
        <Section title="Repository" bare>
          <p className="hint onpage">
            This page shows the files of the repository as a worker packed them. It does not
            follow the work of the agents by itself.
          </p>
          <Loading unknown={unknown}>{said === null && "The repository is loading."}</Loading>
          {said !== null && (
            <>
              <Card title="What is shown">
                <p role="status">{sayState(pack)}</p>
                {pack?.state === "ready" && (
                  <Contents pack={pack} remote={(project.remote ?? "") !== ""} />
                )}
                {!atWork && (
                  // Another state that was packed is the one that the choice begins with.
                  <StateChoice
                    key={JSON.stringify(pack?.wanted ?? null)}
                    pack={pack}
                    sending={sending}
                    send={begin}
                  >
                    {/* The archive is the state that the tree shows. */}
                    {pack?.state === "ready" && pack.commit !== null && (
                      <DownloadButton
                        href={contentOfPackAddress(project.id, pack.commit)}
                        what="the repository"
                      />
                    )}
                  </StateChoice>
                )}
                {failed !== null && <p role="alert">{failed}</p>}
              </Card>
              {pack?.state === "ready" && (
                // A new pack is another state. The tree begins anew with it.
                <Tree
                  key={`${pack.commit ?? ""} ${pack.changed_at}`}
                  label="Files of the repository"
                >
                  <FolderOfPack projectId={project.id} path="" />
                </Tree>
              )}
            </>
          )}
        </Section>
      </Sheet>
    </>
  );
}

function sayState(pack: Pack | null): ReactNode {
  switch (pack?.state) {
    case undefined:
      return "No worker has packed the repository yet. Its files stand here once one did, and that can take some time.";
    case "waiting":
      return (
        <>
          <Named pack={pack} /> was asked for at <Time value={pack.asked_at} />. No worker has
          begun to pack it yet.
        </>
      );
    case "packing":
      return (
        <>
          A worker began to pack <Named pack={pack} inside /> at{" "}
          <Time value={pack.changed_at} />. Its files stand here when it is done.
        </>
      );
    case "ready":
      return (
        <>
          These are the files of <Held pack={pack} />.
          {pack.wanted?.kind !== "commit" &&
            " What changed after that is not among them. Pack the repository again to see it."}
        </>
      );
    case "failed":
      return (
        <>
          Packing <Named pack={pack} inside /> failed at <Time value={pack.changed_at} />. {pack.reason}
        </>
      );
  }
}

interface FolderProps {
  projectId: string;
  /** The folder from the top, with `/` between its parts. Empty for the top. */
  path: string;
}

/** What one folder of the pack holds. A folder in it loads when a person opens it. */
function FolderOfPack({ projectId, path }: FolderProps) {
  const { data, unknown } = useFolderOfPack(projectId, path);
  // Every pack has its top folder. So there it is the request that the server lacks.
  if (unknown && path === "") {
    return (
      <TreeNote>
        <Loading unknown />
      </TreeNote>
    );
  }
  if (unknown) return <TreeNote>The pack has no such folder.</TreeNote>;
  if (data === null) return <TreeNote>The files are loading.</TreeNote>;
  if (data.folder === null) {
    return (
      <TreeNote>No pack is ready any more. Pack the repository again to see its files.</TreeNote>
    );
  }
  const { commit, folders, files, more } = data.folder;
  const below = (name: string) => (path === "" ? name : `${path}/${name}`);
  return (
    <>
      {folders.map((name) => (
        <TreeFolder key={name} name={showHidden(name)}>
          <FolderOfPack projectId={projectId} path={below(name)} />
        </TreeFolder>
      ))}
      {files.map((file) => (
        <FileOfPack
          key={file.name}
          file={file}
          path={below(file.name)}
          address={fileOfPackAddress(projectId, below(file.name), commit)}
        />
      ))}
      {folders.length + files.length === 0 && <TreeNote>Nothing is in it.</TreeNote>}
      {more > 0 && (
        <TreeNote>
          and {more.toLocaleString()} more, which this page does not name
        </TreeNote>
      )}
    </>
  );
}

interface FileProps {
  file: RepositoryFile;
  /** The file from the top of the repository. */
  path: string;
  /** Where the server hands it out, to look at and to download. */
  address: string;
}

/** One file of the pack, with its preview and its download. */
function FileOfPack({ file, path, address }: FileProps) {
  const [open, setOpen] = useState(false);
  const shown: ShownFile = { name: file.name, kind: file.kind, size: file.size };
  const name = showHidden(file.name);
  if (file.link) {
    return (
      <TreeFile name={name} about="a link, which the pack does not hold" />
    );
  }
  // A text is read up to a limit. A picture and a PDF are loaded whole.
  const fits = previewOf(file.kind, true) === "text" || file.size <= MAX_FILE;
  return (
    <TreeFile
      name={name}
      about={saySize(file.size)}
      tools={
        <>
          {fits && (
            <PreviewButton
              file={shown}
              what={path}
              unknownAsText
              open={() => {
                setOpen(true);
              }}
            />
          )}
          <DownloadButton href={address} what={path} />
        </>
      }
    >
      {open && (
        <Preview
          file={shown}
          at={{ look: address, content: address }}
          unknownAsText
          close={() => {
            setOpen(false);
          }}
        />
      )}
    </TreeFile>
  );
}
