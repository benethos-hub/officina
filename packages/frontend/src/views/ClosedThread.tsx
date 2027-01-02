import type { Project, ResultOfThread, Thread } from "../api/types";
import { HintedButton } from "../blocks/Button";
import { NoField } from "../blocks/History";
import { openAgain } from "../live/threads";
import { useMay } from "./access";
import { usePersons } from "./persons";
import { onOpening } from "./result";
import { useSending } from "./sending";

interface Props {
  thread: Thread;
  /** The project of the thread, or null while it loads. */
  project: Project | null;
}

/**
 * What stands in place of the field of a closed thread: who closed it, and the button that
 * opens it again. While its result is on its way, the server would refuse that.
 */
export function ClosedThread({ thread, project }: Props) {
  const { first } = usePersons();
  const mayAct = useMay("operate");
  const closer = thread.closed_by_user;
  const onItsWay = ON_ITS_WAY[thread.result?.state ?? "not_asked"];
  const canOpen = onItsWay === undefined && project !== null && project.archived_at == null;
  return (
    <NoField way={mayAct && canOpen && <OpenAgain thread={thread} project={project} />}>
      {/* The coordinator closes a thread too, and nobody is known for an old one. */}
      {closer == null ? "The thread is closed." : `${first(closer)} closed the thread.`} It
      takes no more tasks.
      {onItsWay !== undefined && ` ${onItsWay} After that the thread can be opened again.`}
    </NoField>
  );
}

const ON_ITS_WAY: Partial<Record<ResultOfThread["state"], string>> = {
  waiting: "Its result is on its way.",
  joining: "An agent still brings its result together with the start of the project.",
  requesting: "Its result is on its way to the Git server.",
};

function OpenAgain({ thread, project }: { thread: Thread; project: Project }) {
  const { sending, failed, send } = useSending();
  return (
    <>
      <HintedButton
        small
        disabled={sending}
        onClick={() => {
          void send(() => openAgain(thread.id));
        }}
        hint={onOpening(thread, project)}
      >
        Open it again
      </HintedButton>
      {failed !== null && <p role="alert">{failed}</p>}
    </>
  );
}
