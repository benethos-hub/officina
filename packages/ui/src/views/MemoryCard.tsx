import { useState } from "react";

import type { Project } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Card, Fact, Facts } from "../blocks/Card";
import { Form, Input } from "../blocks/Form";
import { Meter } from "../blocks/Meter";
import { canChangeMemory, useArchive } from "../live/memory";
import { MAX_PART_OF_TASK, changeProject } from "../live/projects";
import { ClearArchive } from "./ClearArchive";
import { useSending } from "./sending";
import { saySize } from "./size";

interface Props {
  project: Project;
  /** A link led to this card. */
  led: boolean;
}

/** How much of the memory goes along with each task and how much of it is kept. */
export function MemoryCard({ project, led }: Props) {
  const { pinned_size: pinned, thread_points_size: ofThread, archive_size: kept } = project;
  const [changing, setChanging] = useState(false);
  const [stand, setStand] = useState(0);
  const archive = useArchive(kept === undefined ? null : project.id, stand);
  // A server of an earlier version has no memory.
  if (pinned === undefined || ofThread === undefined) return null;
  return (
    <Card
      title="Memory"
      led={led}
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
          kept={kept}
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
            {kept !== undefined && (
              <Fact name="Archive">
                {archive === null ? (
                  `up to ${saySize(kept)}`
                ) : (
                  <Meter label="Used of the archive" used={archive.size} most={archive.limit}>
                    {saySize(archive.size)} of {saySize(archive.limit)},{" "}
                    {archive.points.toLocaleString()} {archive.points === 1 ? "point" : "points"}
                  </Meter>
                )}
              </Fact>
            )}
          </Facts>
          <p className="hint">
            An agent looks up the rest when it needs it. What goes along counts toward each of
            its requests.
          </p>
          {archive !== null && (
            <>
              <p className="hint">
                {archive.full && "The archive is full. It still takes new points. "}
                The archive keeps what each agent marked, in its own words, also what nobody took
                in. An entry leads there to its original.
              </p>
              {canChangeMemory(project) && (
                <ClearArchive
                  projectId={project.id}
                  archive={archive}
                  again={() => {
                    setStand((before) => before + 1);
                  }}
                />
              )}
            </>
          )}
        </>
      )}
    </Card>
  );
}

interface FieldsProps {
  projectId: string;
  pinned: number;
  ofThread: number;
  /** The most that the archive holds, in bytes. A server of an earlier version has none. */
  kept: number | undefined;
  done: () => void;
}

/** What the server counts as a megabyte. */
const MEGABYTE = 1_000_000;

function Fields({ projectId, pinned, ofThread, kept, done }: FieldsProps) {
  const [ofPinned, setOfPinned] = useState(String(pinned));
  const [ofPoints, setOfPoints] = useState(String(ofThread));
  const [megabytes, setMegabytes] = useState(String((kept ?? 0) / MEGABYTE));
  const { sending, failed, send } = useSending();

  function keep() {
    void send(async () => {
      await changeProject(projectId, {
        pinned_size: Number(ofPinned),
        thread_points_size: Number(ofPoints),
        ...(kept !== undefined && {
          archive_size: Math.round(Number(megabytes) * MEGABYTE),
        }),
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
      {kept !== undefined && (
        <Input
          label="Megabytes of the archive"
          value={megabytes}
          change={setMegabytes}
          short
          type="number"
          required
          min={1}
          max={1000}
          step="any"
          hint="A full archive stops nothing, and nothing goes by itself. The page of the memory says when it is full."
        />
      )}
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
