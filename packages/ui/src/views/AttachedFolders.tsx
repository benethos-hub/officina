import { useState } from "react";

import type { Project } from "../api/types";
import { Button } from "../blocks/Button";
import { holds } from "../blocks/Filters";
import { Entry } from "../blocks/Rows";
import { removeFolder } from "../live/foldersAndLinks";
import { AttachedPart } from "./AttachedPart";
import { FolderForm } from "./FolderForm";
import { MAX_FOLDERS } from "./folderNames";
import { Removing } from "./Removing";

interface Props {
  project: Project;
  /** The words that a person looks for. */
  words: string;
}

/** The folders at the workers that the agents of the project read. */
export function AttachedFolders({ project: { id, folders }, words }: Props) {
  // A server of an earlier version knows no folders.
  if (folders === undefined) return null;
  const shown = folders.filter((name) => holds(name, words));
  return (
    <AttachedPart
      title="Folders"
      hint="Folders at the workers with papers that the agents of the project read, such as plans or contracts. They write nothing there."
      adds={{
        what: "folder",
        form: (close) => <FolderForm projectId={id} taken={folders} close={close} />,
      }}
      isFull={folders.length >= MAX_FOLDERS}
      count={shown.length}
      none="No folder yet."
      words={words}
    >
      {shown.map((name) => (
        <FolderEntry key={name} projectId={id} name={name} />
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
