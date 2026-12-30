import { useState } from "react";

import type { ProjectFile } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { FilePick, Form, Input } from "../blocks/Form";
import { MAX_ALL, MAX_FILE, saveFile, sideOf } from "../live/files";
import { MAX_NAME, fittingName, whyNot } from "./fileName";
import { useSending } from "./sending";
import { saySize, whyTooLarge } from "./size";

interface Props {
  projectId: string;
  /** The files that the project has on both sides, since a name stands there once. */
  files: ProjectFile[];
  done: () => void;
}

/**
 * The form that saves a file of a person in a project, as an attachment.
 *
 * The name and the size are checked before the file is sent. The limit for all
 * files together is known to the server alone, which says when it is reached.
 */
export function AddFile({ projectId, files, done }: Props) {
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState("");
  const { sending, failed, send } = useSending();
  const before = files.find((one) => one.name === name);
  const tooLarge = file === null ? null : whyTooLarge(file.size);
  const wrong = file === null ? null : (whyNot(name) ?? whyNotOverResult(before));

  function pick(picked: File | null) {
    setFile(picked);
    // A name with spaces or marks is refused, so one that fits is offered.
    setName(picked === null ? "" : fittingName(picked.name));
  }

  function save() {
    // The Enter key sends a form whose button is switched off.
    if (file === null || tooLarge !== null || wrong !== null) return;
    void send(async () => {
      await saveFile(projectId, name, file, "attachments");
      done();
    });
  }

  return (
    <div className="alone">
      <Card title="Add a file">
        <Form label="Add a file" send={save}>
          <FilePick
            label="File"
            pick={pick}
            hint={`A file has at most ${saySize(MAX_FILE)}. All versions of all files of a project have at most ${saySize(MAX_ALL)} together.`}
          />
          {file !== null && (
            <Input
              label="Name in the project"
              value={name}
              change={setName}
              maxLength={MAX_NAME}
              hint={hintOf(file.name, name, before)}
            />
          )}
          {tooLarge !== null && <p role="alert">{tooLarge}</p>}
          {wrong !== null && <p role="alert">{wrong}</p>}
          <Buttons>
            <Button
              look="main"
              type="submit"
              disabled={sending || file === null || tooLarge !== null || wrong !== null}
            >
              {sending ? "Saving" : "Save the file"}
            </Button>
            <Button onClick={done}>Cancel</Button>
          </Buttons>
          {failed !== null && <p role="alert">{failed}</p>}
        </Form>
      </Card>
    </div>
  );
}

/** A result keeps its name for itself. The server refuses an attachment under it. */
function whyNotOverResult(before: ProjectFile | undefined): string | null {
  if (before === undefined || sideOf(before) === "attachments") return null;
  return "A result has this name. Give this file another name, or give the result a new version on the page Results.";
}

/** Say what happens with the name: it was changed, or it gets a new version. */
function hintOf(given: string, name: string, before: ProjectFile | undefined): string {
  const said = [];
  if (name !== given) {
    said.push(`The file is named "${given}" on your machine.`);
  }
  said.push("A name is one word with an ending. You can change it.");
  if (before !== undefined && sideOf(before) === "attachments") {
    said.push(
      `A file of this name exists. This one becomes its version ${String(before.version + 1)}.`,
    );
  }
  return said.join(" ");
}
