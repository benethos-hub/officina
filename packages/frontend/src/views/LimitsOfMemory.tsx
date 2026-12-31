import { useState } from "react";

import type { MemoryArchive, Project } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Fact, Facts } from "../blocks/Card";
import { Fold } from "../blocks/Fold";
import { Form, Input } from "../blocks/Form";
import { Meter } from "../blocks/Meter";
import { canChangeMemory } from "../live/memory";
import { MAX_PART_OF_TASK, changeProject } from "../live/projects";
import { ClearArchive } from "./ClearArchive";
import { useSending } from "./sending";
import { saySize } from "./size";

interface Props {
  project: Project;
  /** What the archive holds, or null when the server has none or it still loads. */
  archive: MemoryArchive | null;
  /** Load the numbers of the archive anew. */
  again: () => void;
  /** Begin with the question what is removed from the archive. */
  clearing: boolean;
}

/**
 * How much of the memory goes along with each task and how much of it is kept. A person
 * seldom needs that, so it is folded.
 */
export function LimitsOfMemory({ project, archive, again, clearing }: Props) {
  const { pinned_size: pinned, thread_points_size: ofThread, archive_size: kept } = project;
  const { directory_size: directory } = project;
  const [doing, setDoing] = useState<"change" | "clear" | null>(clearing ? "clear" : null);
  const close = () => {
    setDoing(null);
  };
  // A server of an earlier version has no memory.
  if (pinned === undefined || ofThread === undefined) return null;
  return (
    <section className="limits" aria-label="Limits and archive">
      <Fold summary="Limits and archive" open={clearing}>
        {doing === "change" ? (
          <Fields
            projectId={project.id}
            pinned={pinned}
            directory={directory}
            ofThread={ofThread}
            kept={kept}
            done={close}
          />
        ) : (
          <>
            <Facts>
              <Fact name="With a task">
                {`up to ${pinned.toLocaleString()} characters of pinned entries, ${
                  directory === undefined
                    ? ""
                    : `up to ${directory.toLocaleString()} of the directory of the others, `
                }and up to ${ofThread.toLocaleString()} of the points of its thread`}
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
              An agent looks up the rest when it needs it. What goes along counts toward each
              of its requests.
            </p>
            {archive !== null && (
              <p className="hint">
                {archive.full && "The archive is full. It still takes new points. "}
                The archive keeps what each agent marked, in its own words, also what nobody
                took in. An entry leads there to its original.
              </p>
            )}
            {doing === "clear" && archive !== null ? (
              <ClearArchive
                projectId={project.id}
                archive={archive}
                again={again}
                close={close}
              />
            ) : (
              <Buttons>
                <Button
                  small
                  onClick={() => {
                    setDoing("change");
                  }}
                >
                  Change the limits
                </Button>
                {archive !== null && canChangeMemory(project) && (
                  <Button
                    small
                    onClick={() => {
                      setDoing("clear");
                    }}
                  >
                    Make room
                  </Button>
                )}
              </Buttons>
            )}
          </>
        )}
      </Fold>
    </section>
  );
}

interface FieldsProps {
  projectId: string;
  pinned: number;
  /** Undefined at a server of an earlier version, which writes no directory. */
  directory: number | undefined;
  ofThread: number;
  /** The most that the archive holds, in bytes. A server of an earlier version has none. */
  kept: number | undefined;
  done: () => void;
}

/** What the server counts as a megabyte. */
const MEGABYTE = 1_000_000;

function Fields({ projectId, pinned, directory, ofThread, kept, done }: FieldsProps) {
  const [ofPinned, setOfPinned] = useState(String(pinned));
  const [ofDirectory, setOfDirectory] = useState(String(directory ?? 0));
  const [ofPoints, setOfPoints] = useState(String(ofThread));
  const [megabytes, setMegabytes] = useState(String((kept ?? 0) / MEGABYTE));
  const { sending, failed, send } = useSending();

  function keep() {
    void send(async () => {
      await changeProject(projectId, {
        pinned_size: Number(ofPinned),
        ...(directory !== undefined && { directory_size: Number(ofDirectory) }),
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
    <Form label="Change the limits of the memory" send={keep}>
      <Input
        label="Characters of the pinned entries"
        value={ofPinned}
        change={setOfPinned}
        short
        {...limits}
        hint="Pinned entries go along whole with every task. With 0 none can be pinned."
      />
      {directory !== undefined && (
        <Input
          label="Characters of the directory"
          value={ofDirectory}
          change={setOfDirectory}
          short
          {...limits}
          hint="An agent gets one line for each entry that does not go along whole, the newest first. With 0 it is told only how many there are."
        />
      )}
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
          hint="A full archive stops nothing, and nothing goes by itself. This page says when it is full."
        />
      )}
      <Buttons>
        <Button look="main" type="submit" disabled={sending}>
          Keep the limits
        </Button>
        <Button onClick={done}>Cancel</Button>
      </Buttons>
      {failed !== null && <p role="alert">{failed}</p>}
    </Form>
  );
}
