import type { Chat } from "../api/types";
import { usePersons } from "./persons";

/** Whose chat it is, for the head of a page. Nothing for the one who owns it. */
export function useWhoseChat(chat: Chat | null): string | undefined {
  const { inside, isOther } = usePersons();
  if (chat === null || !isOther(chat.opened_by_user)) return undefined;
  return `A chat of ${inside(chat.opened_by_user)}.`;
}
