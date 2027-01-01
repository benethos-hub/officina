import type { ReactNode } from "react";

import { askForPack } from "../api/repositoryPack";
import type { LeftOut, RepositoryPack as Pack } from "../api/repositoryPack";
import type { Project } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Fact, Facts } from "../blocks/Card";
import { Fold } from "../blocks/Fold";
import { Commit } from "./Commit";
import { showHidden } from "./hidden";
import { useSending } from "./sending";
import { saySize } from "./size";
import { Time } from "./Time";

interface Props {
  project: Project;
  /** The newest one, or null when there is none. */
  pack: Pack | null;
  /** A pack was asked for. */
  asked: () => void;
  /** The button for the download. It stands beside the one of the pack. */
  children: ReactNode;
}

/** How the repository of a project gets into its archive, and how far that is. */
export function RepositoryPack({ project, pack, asked, children }: Props) {
  const { sending, failed, send } = useSending();
  const atWork = pack?.state === "waiting" || pack?.state === "packing";

  function begin() {
    void send(async () => {
      await askForPack(project.id);
      asked();
    });
  }

  return (
    <>
      <p role="status">{sayState(pack)}</p>
      {pack?.state === "ready" && (
        <Contents pack={pack} remote={(project.remote ?? "") !== ""} />
      )}
      <Buttons>
        {children}
        {!atWork && (
          <Button small disabled={sending} onClick={begin}>
            {pack === null ? "Pack the repository" : "Pack the repository again"}
          </Button>
        )}
      </Buttons>
      {failed !== null && <p role="alert">{failed}</p>}
    </>
  );
}

function sayState(pack: Pack | null): ReactNode {
  switch (pack?.state) {
    case undefined:
      return "The repository is not in it yet. A worker has to pack it first, and that can take some time.";
    case "waiting":
      return (
        <>
          <Named pack={pack} /> was asked for at <Time value={pack.asked_at} />. No worker has
          begun to pack it yet. Until it is ready the archive comes without the repository.
        </>
      );
    case "packing":
      return (
        <>
          A worker began to pack <Named pack={pack} inside /> at{" "}
          <Time value={pack.changed_at} />. Until it is ready the archive comes without the
          repository.
        </>
      );
    case "ready":
      return (
        <>
          The repository is in it, as the folder repository. It holds <Held pack={pack} />.
          {pack.wanted?.kind !== "commit" && " What changed after that is not in it."}
          {pack.wanted !== null &&
            " A person chose this state. Packed again, it is the one where a new thread starts."}
        </>
      );
    case "failed":
      return (
        <>
          The repository is not in it. Packing it failed at <Time value={pack.changed_at} />.{" "}
          {pack.reason}
        </>
      );
  }
}

interface NamedProps {
  pack: Pack;
  /** It stands in the middle of a sentence. */
  inside?: boolean;
}

/** What a person asked for: the repository, or a state of it. */
export function Named({ pack: { wanted }, inside = false }: NamedProps) {
  const the = inside ? "the" : "The";
  if (wanted === null) return `${the} repository`;
  return (
    <>
      {the} {wanted.kind} <code className="branch">{showHidden(wanted.name)}</code> of the
      repository
    </>
  );
}

/**
 * Which state a pack holds, as a part of a sentence. A pack does not follow its branch, so
 * the words name the time at which it was packed. A commit never changes.
 */
export function Held({ pack }: { pack: Pack }) {
  const at = <Time value={pack.changed_at} />;
  if (pack.wanted?.kind === "commit" && pack.commit !== null) {
    return (
      <>
        the commit <Commit name={pack.commit} />, which a worker packed at {at}
      </>
    );
  }
  const tag = tagOf(pack);
  const name = tag ?? pack.branch;
  return (
    <>
      {name === null ? (
        "the repository"
      ) : (
        <>
          the {tag === null ? "branch" : "tag"}{" "}
          <code className="branch">{showHidden(name)}</code>
        </>
      )}{" "}
      as it was when a worker packed it, at {at}
    </>
  );
}

function tagOf({ wanted }: Pack): string | null {
  return wanted?.kind === "tag" ? wanted.name : null;
}

/** Which state of the repository a pack holds, and what it lacks. */
export function Contents({ pack, remote }: { pack: Pack; remote: boolean }) {
  const tag = tagOf(pack);
  return (
    <>
      <Facts>
        {tag !== null && (
          <Fact name="Tag">
            <code className="branch">{showHidden(tag)}</code>
          </Fact>
        )}
        {(pack.wanted === null || pack.wanted.kind === "branch") && (
          <Fact name="Branch">
            {pack.branch === null ? (
              "none"
            ) : (
              <code className="branch">{showHidden(pack.branch)}</code>
            )}
          </Fact>
        )}
        {pack.commit !== null && (
          <Fact name="Commit">
            <Commit name={pack.commit} />
            {pack.committed_at !== null && (
              <>
                {" "}
                of <Time value={pack.committed_at} />
              </>
            )}
          </Fact>
        )}
        {pack.size !== null && <Fact name="Size">{saySize(pack.size)}</Fact>}
        {pack.gone_at !== null && (
          <Fact name="There until">
            <Time value={pack.gone_at} />
          </Fact>
        )}
      </Facts>
      {remote && pack.wanted?.kind !== "commit" && (
        <p className="hint">
          This is the state that was fetched from the remote last. The remote can be newer.
        </p>
      )}
      <NotInIt entries={pack.left_out} more={pack.more_left_out} />
    </>
  );
}

const WHAT: Record<LeftOut["what"], string> = {
  repository: "a repository inside this one",
  link: "a link that leads out of the repository",
  unsafe_name: "a name that is not safe to unpack",
};

/** The entries of the repository that the pack lacks, each with the reason. */
function NotInIt({ entries, more }: { entries: LeftOut[]; more: number }) {
  const all = entries.length + more;
  if (all === 0) return null;
  return (
    <Fold
      summary={`${String(all)} ${all === 1 ? "entry" : "entries"} of the repository left out`}
    >
      <ul>
        {entries.map(({ path, what }) => (
          <li key={path}>
            <code className="branch">{showHidden(path)}</code>, {WHAT[what]}
          </li>
        ))}
        {more > 0 && <li>and {more} more</li>}
      </ul>
    </Fold>
  );
}
