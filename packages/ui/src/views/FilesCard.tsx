import { useState } from "react";

import type { FilePlace, Project } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Card, Fact, Facts } from "../blocks/Card";
import { Form, Select } from "../blocks/Form";
import { Link } from "../blocks/Link";
import { useFiles } from "../live/files";
import { changeProject } from "../live/projects";
import { filesAddress } from "./address";
import { ON_PLACES, PLACES } from "./filePlace";
import { useSending } from "./sending";

/** Say a number of files in words. */
function sayFiles(count: number): string {
  return count === 1 ? "1 file" : `${String(count)} files`;
}

/** Where the files of the project lie. That can change while the project has none. */
export function FilesCard({ project }: { project: Project }) {
  const files = useFiles(project.id);
  const [changing, setChanging] = useState(false);
  // A server of an earlier version keeps every file itself and says nothing on it.
  const place = project.files_at ?? "server";
  const has = files !== null && files.length > 0;
  return (
    <Card
      title="Files"
      tools={
        !changing &&
        files !== null &&
        !has && (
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
          place={place}
          done={() => {
            setChanging(false);
          }}
        />
      ) : (
        <>
          <Facts>
            <Fact name="Place">{PLACES.find(([one]) => one === place)?.[1]}</Fact>
            <Fact name="Files">
              {files === null ? (
                "loading"
              ) : has ? (
                <Link href={filesAddress(project.id)}>{sayFiles(files.length)}</Link>
              ) : (
                "none"
              )}
            </Fact>
          </Facts>
          <p className="hint">
            {has
              ? "The place stays as it is, since the project has files."
              : "The place can change while the project has no files."}
          </p>
        </>
      )}
    </Card>
  );
}

interface FieldsProps {
  project: Project;
  place: FilePlace;
  done: () => void;
}

function Fields({ project, place, done }: FieldsProps) {
  const [chosen, setChosen] = useState<string>(place);
  const { sending, failed, send } = useSending();

  function keep() {
    void send(async () => {
      await changeProject(project.id, { files_at: chosen === "disk" ? "disk" : "server" });
      done();
    });
  }

  return (
    <Form label="Change the place of the files" send={keep}>
      <Select
        label="The files of the project lie"
        value={chosen}
        change={setChosen}
        choices={PLACES}
        hint={ON_PLACES}
      />
      <Buttons>
        <Button look="main" type="submit" disabled={sending}>
          Keep the place
        </Button>
        <Button onClick={done}>Cancel</Button>
      </Buttons>
      {/* The server refuses a change once the project has files. */}
      {failed !== null && <p role="alert">{failed}</p>}
    </Form>
  );
}
