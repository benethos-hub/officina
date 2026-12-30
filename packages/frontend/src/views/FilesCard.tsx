import { useState } from "react";

import type { FilePlace, Project } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Card, Fact, Facts } from "../blocks/Card";
import { Form, Select } from "../blocks/Form";
import { Link } from "../blocks/Link";
import { useCountOfFiles } from "../live/files";
import { changeProject } from "../live/projects";
import { attachmentsAddress, resultsAddress } from "./address";
import { ON_PLACES, PLACES } from "./filePlace";
import { useSending } from "./sending";

/** Where the files of the project lie. That can change while the project has none. */
export function FilesCard({ project }: { project: Project }) {
  const attached = useCountOfFiles(project.id, "attachments");
  const results = useCountOfFiles(project.id, "results");
  const [changing, setChanging] = useState(false);
  // A server of an earlier version keeps every file itself and says nothing on it.
  const place = project.files_at ?? "server";
  const count = attached === null || results === null ? null : attached + results;
  const has = count !== null && count > 0;
  return (
    <Card
      title="Files"
      tools={
        !changing &&
        count === 0 && (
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
              {count === null && "loading"}
              {count === 0 && "none"}
              {has && <OnPages id={project.id} attached={attached ?? 0} results={results ?? 0} />}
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

interface OnPagesProps {
  id: string;
  attached: number;
  results: number;
}

/** How many files each of the two pages lists, with the ways there. */
function OnPages({ id, attached, results }: OnPagesProps) {
  return (
    <>
      {attached > 0 && <Link href={attachmentsAddress(id)}>{attached} in Attachments</Link>}
      {attached > 0 && results > 0 && ", "}
      {results > 0 && <Link href={resultsAddress(id)}>{results} in Results</Link>}
    </>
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
