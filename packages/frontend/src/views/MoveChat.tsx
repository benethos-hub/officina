import { useState } from "react";

import type { Chat, MoveOfChat, Project } from "../api/types";
import { Ask } from "../blocks/Ask";
import { Button, Buttons } from "../blocks/Button";
import { Picks } from "../blocks/Filters";
import { Check, Form, Input, Select } from "../blocks/Form";
import { Link } from "../blocks/Link";
import { moveChat } from "../live/chats";
import { useProjects } from "../live/projects";
import { ALL_SETTINGS, threadAddress } from "./address";
import { useSending } from "./sending";
import "./chat.css";
import "./turn.css";

type To = "there" | "new";

const WAYS = [
  { value: "there" as const, label: "A project that is there" },
  { value: "new" as const, label: "A new project" },
];

interface Props {
  chat: Chat;
  cancel: () => void;
}

/**
 * The form that takes a chat into a project.
 *
 * It says what follows before a person presses the button, since there is no way back. Until
 * then the chat is seen by its user alone.
 */
export function MoveChat({ chat, cancel }: Props) {
  const all = useProjects();
  return (
    <Ask label="Continue in a project" putAway={cancel}>
      <h3>In which project does this chat go on?</h3>
      {all === null ? (
        <p className="none">The projects are loading.</p>
      ) : (
        // A project in the archive takes no chat.
        <Where
          chat={chat}
          projects={all.filter((one) => one.archived_at == null)}
          cancel={cancel}
        />
      )}
    </Ask>
  );
}

function Where({ chat, projects, cancel }: Props & { projects: Project[] }) {
  const [way, setWay] = useState<To | null>(null);
  const [picked, setPicked] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [makes, setMakes] = useState(false);
  const { sending, failed, send } = useSending();
  // Without a project there is none to pick.
  const to = way ?? (projects.length === 0 ? "new" : "there");
  const target =
    to === "there" ? (projects.find((one) => one.id === picked) ?? projects[0]) : undefined;
  const files = chat.runs.reduce((count, run) => count + (run.attachments?.length ?? 0), 0);
  const why = whyNot(chat, target, files);

  function go() {
    if (why !== null) return;
    const where: MoveOfChat | null =
      to === "new"
        ? { new_project: { name, makes_repository: makes } }
        : target === undefined
          ? null
          : { project_id: target.id };
    if (where === null) return;
    void send(async () => {
      await moveChat(chat.id, where);
      // The chat is a thread now, with the id that it had. The way back has no chat.
      window.location.replace(threadAddress(chat.id));
    });
  }

  return (
    <Form label="Continue in a project" send={go}>
      {projects.length > 0 && (
        <Picks label="Which project" choices={WAYS} picked={to} pick={setWay} />
      )}
      {to === "there" ? (
        <Select
          label="Project"
          value={target?.id ?? ""}
          change={setPicked}
          choices={projects.map((one) => [one.id, one.name] as const)}
        />
      ) : (
        <>
          <Input
            label="Name"
            value={name}
            change={setName}
            short
            required
            maxLength={60}
            pattern="[a-z0-9]+(-[a-z0-9]+)*"
            title="Small letters and digits, with single hyphens between them."
            hint="Small letters, digits and hyphens. It cannot be changed later."
          />
          <Check
            label="The system makes a repository for it"
            hint="Without one its agents work on text alone. For a repository that exists, enter the project on the overview first and pick it here."
            checked={makes}
            change={setMakes}
          />
        </>
      )}
      {why === null ? (
        <WhatFollows target={target} name={name} files={files} />
      ) : (
        <p className="note" role="alert">
          {why}
        </p>
      )}
      <Buttons>
        <Button
          look="main"
          type="submit"
          disabled={sending || why !== null || (to === "new" && name === "")}
        >
          {target === undefined
            ? "Enter the project and continue there"
            : `Continue in ${target.name}`}
        </Button>
        <Button onClick={cancel}>Stay in the chat</Button>
      </Buttons>
      {failed !== null && <p role="alert">{failed}</p>}
    </Form>
  );
}

/** Why the chat cannot go there now, or null. */
function whyNot(chat: Chat, target: Project | undefined, files: number): string | null {
  const busy = chat.runs.some(
    ({ state }) => state === "opened" || state === "running" || state === "waiting",
  );
  if (busy) return "The agent still answers. The chat can go on in a project once it is done.";
  if (target?.files_at === "disk" && files > 0) {
    return `The files of ${target.name} lie on a disk, and the server cannot write there. A chat with files cannot go into this project.`;
  }
  return null;
}

interface FollowsProps {
  target: Project | undefined;
  name: string;
  /** How many files went with the texts of the chat. */
  files: number;
}

function WhatFollows({ target, name, files }: FollowsProps) {
  const project = target?.name ?? (name === "" ? "the new project" : name);
  return (
    <ul className="follows" aria-label="What follows">
      <li>The chat becomes a thread of {project} and leaves the list of the chats.</li>
      <li>
        {target === undefined ? (
          <>
            The project begins with the values from the{" "}
            <Link href={ALL_SETTINGS}>settings for all projects</Link>. Its own settings can
            change them.
          </>
        ) : (
          "The next task goes to the agents of the project. They get its instructions, and its repository when it has one."
        )}
      </li>
      {files > 0 && (
        <li>
          {files === 1 ? "Its file becomes a file" : `Its ${String(files)} files become files`}{" "}
          of the project. A file whose name is taken there gets a number behind its name.
        </li>
      )}
      <li>
        From then on every user of this server sees the whole chat and its files,{" "}
        <b>and there is no way back.</b>
      </li>
    </ul>
  );
}
