import { useState } from "react";

import type { Chat, MoveOfChat, Project, Thread } from "../api/types";
import { Ask } from "../blocks/Ask";
import { Button, Buttons } from "../blocks/Button";
import { Picks } from "../blocks/Filters";
import { Form, Input, Select } from "../blocks/Form";
import { Loading } from "../blocks/Loading";
import { Link } from "../blocks/Link";
import { moveChat } from "../live/chats";
import { useLoadedProjects } from "../live/projects";
import { useMayAt } from "./access";
import { ALL_SETTINGS, threadAddress } from "./address";
import { fromHere } from "./fromHere";
import {
  NO_REPOSITORY,
  NotStored,
  RepositoryChoice,
  credentialOf,
  keepCredential,
} from "./RepositoryChoice";
import { usePersons } from "./persons";
import type { Persons } from "./persons";
import { whyNot as whyNotRepository } from "./repositoryRule";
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
  /**
   * Called with true when the move begins, and with false when it is refused. While it is
   * under way the chat can be gone already, and the note behind it still has to be read.
   */
  moves: (now: boolean) => void;
  cancel: () => void;
}

/**
 * The form that takes a chat into a project.
 *
 * It says what follows before a person presses the button, since there is no way back. Until
 * then the chat is seen by its owner and by those it is shared with.
 */
export function MoveChat({ chat, moves, cancel }: Props) {
  const { data: all, unknown } = useLoadedProjects();
  const mayAt = useMayAt();
  return (
    <Ask label="Continue in a project" putAway={cancel}>
      <h3>In which project does this chat go on?</h3>
      <Loading unknown={unknown}>{all === null && "The projects are loading."}</Loading>
      {/* A project in the archive takes no chat. */}
      {all !== null && (
        <Where
          chat={chat}
          moves={moves}
          projects={all.filter((one) => one.archived_at == null && mayAt(one, "operate"))}
          cancel={cancel}
        />
      )}
    </Ask>
  );
}

/** The name of a project in the choice. Two users can give theirs the same one. */
function choiceOf({ name, owner }: Project, { inside, isOther }: Persons): string {
  return isOther(owner) ? `${name}, of ${inside(owner)}` : name;
}

function Where({ chat, moves, projects, cancel }: Props & { projects: Project[] }) {
  const persons = usePersons();
  const [way, setWay] = useState<To | null>(null);
  const [picked, setPicked] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [repository, setRepository] = useState(NO_REPOSITORY);
  // The project that the chat is in now, though its credential was not stored.
  const [notStored, setNotStored] = useState<{ id: string; why: string } | null>(null);
  const { sending, failed, send } = useSending();
  // Without a project there is none to pick.
  const to = way ?? (projects.length === 0 ? "new" : "there");
  const target =
    to === "there" ? (projects.find((one) => one.id === picked) ?? projects[0]) : undefined;
  const files = chat.runs.reduce((count, run) => count + run.attachments.length, 0);
  const why = whyNot(chat);

  const server = to === "new" && repository.kind === "server";
  const address = repository.remote.trim();
  const wrong = server ? whyNotRepository({ remote: address }) : null;

  function go() {
    if (why !== null) return;
    const where: MoveOfChat | null =
      to === "new"
        ? {
            new_project: {
              name,
              makes_repository: repository.kind === "empty",
              ...(server && { remote: address }),
            },
          }
        : target === undefined
          ? null
          : { project_id: target.id };
    if (where === null) return;
    // The list of the projects changes with the move, and the form stays as it is.
    setWay(to);
    moves(true);
    const goOn = fromHere();
    void send(async () => {
      const thread = await moved(where);
      const credential = to === "new" ? credentialOf(repository) : null;
      const failed = await keepCredential(thread.project_id, credential);
      if (failed !== null) {
        setNotStored({ id: thread.project_id, why: failed });
        return;
      }
      // The chat is a thread now, with the id that it had. The way back has no chat.
      goOn(threadAddress(chat.id), "replace");
    });
  }

  async function moved(where: MoveOfChat): Promise<Thread> {
    try {
      return await moveChat(chat.id, where);
    } catch (error) {
      moves(false);
      throw error;
    }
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
          choices={projects.map((one) => [one.id, choiceOf(one, persons)] as const)}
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
          <RepositoryChoice typed={repository} change={setRepository} />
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
          disabled={
            sending ||
            why !== null ||
            notStored !== null ||
            (to === "new" && name === "") ||
            (server && address === "") ||
            wrong !== null
          }
        >
          {target === undefined
            ? "Enter the project and continue there"
            : `Continue in ${target.name}`}
        </Button>
        <Button onClick={cancel}>Stay in the chat</Button>
      </Buttons>
      {wrong !== null && <p role="alert">{wrong}</p>}
      {failed !== null && <p role="alert">{failed}</p>}
      {notStored !== null && <NotStored projectId={notStored.id} why={notStored.why} />}
    </Form>
  );
}

/** Why the chat cannot go there now, or null. */
function whyNot(chat: Chat): string | null {
  const busy = chat.runs.some(
    ({ state }) => state === "opened" || state === "running" || state === "waiting",
  );
  if (busy) return "The agent still answers. The chat can go on in a project once it is done.";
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
        From then on everybody with access to the project sees the whole chat and its
        files, <b>and there is no way back.</b>
      </li>
    </ul>
  );
}
