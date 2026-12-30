import { useState } from "react";

import type { Project } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Card, Fact, Facts } from "../blocks/Card";
import { Form, Input } from "../blocks/Form";
import { MAX_PART_OF_TASK, changeProject } from "../live/projects";
import { useSending } from "./sending";

/** How much of the memory goes along with each task, with a way to change it. */
export function MemoryCard({ project }: { project: Project }) {
  const { pinned_size: pinned, thread_points_size: ofThread } = project;
  const [changing, setChanging] = useState(false);
  // A server of an earlier version has no memory.
  if (pinned === undefined || ofThread === undefined) return null;
  return (
    <Card
      title="Memory"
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
          projectId={project.id}
          pinned={pinned}
          ofThread={ofThread}
          done={() => {
            setChanging(false);
          }}
        />
      ) : (
        <>
          <Facts>
            <Fact name="With a task">
              {`up to ${pinned.toLocaleString()} characters of pinned entries, and up to ${ofThread.toLocaleString()} of the points of its thread`}
            </Fact>
          </Facts>
          <p className="hint">
            An agent looks up the rest when it needs it. What goes along counts toward each of
            its requests.
          </p>
        </>
      )}
    </Card>
  );
}

interface FieldsProps {
  projectId: string;
  pinned: number;
  ofThread: number;
  done: () => void;
}

function Fields({ projectId, pinned, ofThread, done }: FieldsProps) {
  const [ofPinned, setOfPinned] = useState(String(pinned));
  const [ofPoints, setOfPoints] = useState(String(ofThread));
  const { sending, failed, send } = useSending();

  function keep() {
    void send(async () => {
      await changeProject(projectId, {
        pinned_size: Number(ofPinned),
        thread_points_size: Number(ofPoints),
      });
      done();
    });
  }

  const limits = { type: "number", required: true, min: 0, max: MAX_PART_OF_TASK };
  return (
    <Form label="Change the memory" send={keep}>
      <Input
        label="Characters of the pinned entries"
        value={ofPinned}
        change={setOfPinned}
        short
        {...limits}
        hint="Pinned entries go along whole with every task. With 0 none can be pinned."
      />
      <Input
        label="Characters of the points of a thread"
        value={ofPoints}
        change={setOfPoints}
        short
        {...limits}
        hint="An agent gets the first line of each, the newest first. With 0 it is told only how many there are."
      />
      <Buttons>
        <Button look="main" type="submit" disabled={sending}>
          Keep the settings
        </Button>
        <Button onClick={done}>Cancel</Button>
      </Buttons>
      {failed !== null && <p role="alert">{failed}</p>}
    </Form>
  );
}
