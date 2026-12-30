import { useState } from "react";

import { Button } from "../blocks/Button";
import { Entry } from "../blocks/Rows";
import { removeFolder } from "../live/foldersAndLinks";
import { AttachedPart } from "./AttachedPart";
import type { Shared } from "./AttachedPart";
import { FolderForm } from "./FolderForm";
import { MAX_FOLDERS } from "./folderNames";
import { Removing } from "./Removing";

interface Props {
  shared: Shared;
  all: string[];
  /** Those that fit what a person looks for. */
  fitting: string[];
}

/** The folders at the workers that the agents of the project read. */
export function AttachedFolders({ shared, all, fitting }: Props) {
  const { projectId, close } = shared;
  return (
    <AttachedPart
      part="folders"
      shared={shared}
      hint={
        <>
          Folders at the workers with papers that the agents of the project read, such as plans
          or contracts. They write nothing there.
          {all.length >= MAX_FOLDERS && " The project has as many folders as it can have."}
        </>
      }
      count={all.length}
      form={<FolderForm projectId={projectId} taken={all} close={close} />}
    >
      {fitting.map((name) => (
        <FolderEntry key={name} projectId={projectId} name={name} />
      ))}
    </AttachedPart>
  );
}

/** One folder. It is a name alone, so there is nothing to change. */
function FolderEntry({ projectId, name }: { projectId: string; name: string }) {
  const [removing, setRemoving] = useState(false);
  return (
    <Entry
      title={name}
      tools={
        <Button
          small
          aria-label={`Remove the folder ${name}`}
          aria-expanded={removing}
          onClick={() => {
            setRemoving(!removing);
          }}
        >
          Remove
        </Button>
      }
    >
      {removing ? (
        <Removing
          question={`Remove the folder ${name}? The agents can no longer read it. What is in it stays at the workers.`}
          button="Remove the folder"
          remove={() => removeFolder(projectId, name)}
          keep={() => {
            setRemoving(false);
          }}
        />
      ) : undefined}
    </Entry>
  );
}
