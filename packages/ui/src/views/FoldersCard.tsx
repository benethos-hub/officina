import { useState } from "react";

import type { Project } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { Area, Form } from "../blocks/Form";
import { changeProject } from "../live/projects";
import { namesOf, whyNot } from "./folderNames";
import { useSending } from "./sending";
import "./files.css";

/** The folders at the workers that the agents of the project read. */
export function FoldersCard({ project }: { project: Project }) {
  const [changing, setChanging] = useState(false);
  // A server of an earlier version knows no folders. It gets no card for them.
  if (project.folders === undefined) return null;
  const folders = project.folders;
  return (
    <Card
      title="Folders"
      tools={
        !changing && (
          <Button
            small
            onClick={() => {
              setChanging(true);
            }}
          >
            Change
          </Button>
        )
      }
    >
      {changing ? (
        <Fields
          project={project}
          folders={folders}
          done={() => {
            setChanging(false);
          }}
        />
      ) : (
        <>
          {folders.length === 0 ? (
            <p>None. The agents read no folder beside their work.</p>
          ) : (
            <ul className="folders" aria-label="Folders of the project">
              {folders.map((name) => (
                <li key={name}>
                  <code className="branch">{name}</code>
                </li>
              ))}
            </ul>
          )}
          <p className="hint">
            A folder holds papers that the agents of the project read, such as plans or
            contracts. They write nothing there. It lies at the workers, under this name
            in their folder for folders.
          </p>
        </>
      )}
    </Card>
  );
}

interface FieldsProps {
  project: Project;
  folders: string[];
  done: () => void;
}

function Fields({ project, folders, done }: FieldsProps) {
  const [text, setText] = useState(folders.join("\n"));
  const { sending, failed, send } = useSending();
  const names = namesOf(text);
  const wrong = whyNot(names);

  function keep() {
    // The Enter key sends a form whose button is switched off.
    if (wrong !== null) return;
    void send(async () => {
      await changeProject(project.id, { folders: names });
      done();
    });
  }

  return (
    <Form label="Change the folders" send={keep}>
      <Area
        label="Folders that the agents read"
        value={text}
        change={setText}
        rows={4}
        placeholder="plans"
        hint="The names of folders at the workers, one in each line. Every agent of the project can read all that is in them, and can pass it on in an answer, a file or a commit."
      />
      {wrong !== null && <p role="alert">{wrong}</p>}
      <Buttons>
        <Button look="main" type="submit" disabled={sending || wrong !== null}>
          Keep the folders
        </Button>
        <Button onClick={done}>Cancel</Button>
      </Buttons>
      {failed !== null && <p role="alert">{failed}</p>}
    </Form>
  );
}
