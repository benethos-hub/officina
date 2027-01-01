import type { NewCredential } from "../api/types";
import { RefusedError } from "../api/post";
import { Picks } from "../blocks/Filters";
import { Input } from "../blocks/Form";
import { Link } from "../blocks/Link";
import { setCredential } from "../live/projects";
import { settingsAddress } from "./address";

/** Where a new project gets its repository from. */
type Kind = "none" | "empty" | "server";

const KINDS = [
  { value: "none" as const, label: "No repository" },
  { value: "empty" as const, label: "An empty one" },
  { value: "server" as const, label: "From a Git server" },
];

const ABOUT: Record<Kind, string> = {
  none: "The agents work on text alone. The project gets no repository later.",
  empty:
    "The system names it. A worker makes it when the first run begins, and a result that is taken moves the start of new threads. It gets no remote later.",
  server:
    "The system names it. A worker clones it when the first run begins. The credential can stay empty for a repository that everybody reads. It is needed for a private one and for a push.",
};

/** What a person has filled in about the repository of a new project. */
export interface RepositoryTyped {
  kind: Kind;
  remote: string;
  branch: string;
  secret: string;
  user: string;
}

export const NO_REPOSITORY: RepositoryTyped = {
  kind: "none",
  remote: "",
  branch: "",
  secret: "",
  user: "",
};

interface Props {
  typed: RepositoryTyped;
  change: (typed: RepositoryTyped) => void;
  /** Ask for the branch to start from too. */
  withBranch?: boolean;
  /** What stands before the branch when none is typed. */
  startsAt?: string;
}

/** The choice of the repository of a new project, with what a Git server needs. */
export function RepositoryChoice({ typed, change, withBranch = false, startsAt }: Props) {
  function text(name: Exclude<keyof RepositoryTyped, "kind">) {
    return {
      value: typed[name],
      change(value: string) {
        change({ ...typed, [name]: value });
      },
    };
  }

  return (
    <>
      <Picks
        label="Repository"
        named
        choices={KINDS}
        picked={typed.kind}
        pick={(kind) => {
          change({ ...typed, kind });
        }}
      />
      <p className="hint">{ABOUT[typed.kind]}</p>
      {typed.kind === "server" && (
        <>
          <Input
            label="Address of the repository"
            {...text("remote")}
            required
            hint="The address for cloning it at a Git server, without a name and a password."
          />
          {withBranch && (
            <Input
              label="Threads start at the branch"
              {...text("branch")}
              short
              placeholder={startsAt}
            />
          )}
          <Input
            label="Token or password"
            {...text("secret")}
            type="password"
            autoComplete="new-password"
            minLength={8}
            maxLength={2000}
            placeholder="none"
            hint="Nobody can read it here again. An agent that works with the remote can read it in its copy. Give a token for this one repository and nothing else."
          />
          <Input
            label="Name of the user"
            {...text("user")}
            autoComplete="off"
            maxLength={200}
            placeholder="most servers take any name beside a token"
          />
        </>
      )}
    </>
  );
}

/** What a person gave to reach the repository with, or null. */
export function credentialOf(typed: RepositoryTyped): NewCredential | null {
  if (typed.kind !== "server" || typed.secret === "") return null;
  const user = typed.user.trim();
  return { secret: typed.secret, ...(user !== "" && { user }) };
}

/** Store the credential of a project that was just entered. Return why it was not, or null. */
export async function keepCredential(
  projectId: string,
  credential: NewCredential | null,
): Promise<string | null> {
  if (credential === null) return null;
  try {
    await setCredential(projectId, credential);
    return null;
  } catch (error) {
    return error instanceof RefusedError ? error.message : "The server cannot be reached.";
  }
}

/** Say that a project is there and its credential is not. */
export function NotStored({ projectId, why }: { projectId: string; why: string }) {
  return (
    <p role="alert">
      The project is entered, and its credential was not stored. {why} It can be entered in the{" "}
      <Link href={settingsAddress(projectId)}>settings of the project</Link>.
    </p>
  );
}
