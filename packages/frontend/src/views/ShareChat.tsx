import { apiPathOfChat } from "../live/chats";
import { useUser } from "../live/session";
import { SharingCard } from "./SharingCard";
import type { Level } from "./SharingCard";

const LEVELS: readonly [Level, ...Level[]] = [
  { access: "read", label: "Reading", says: "Reads the chat and its files. Changes nothing." },
  {
    access: "write",
    label: "Writing",
    says: "Also writes to the agent, answers what it asks and stops its runs.",
  },
];

/** The card that shares a chat. Only the owner of the chat gets to it. */
export function ShareChat({ chatId, close }: { chatId: string; close: () => void }) {
  const owner = useUser();
  return (
    <SharingCard
      at={apiPathOfChat(chatId)}
      thing="chat"
      owner={owner}
      levels={LEVELS}
      mayChange
      putAway={close}
    />
  );
}
