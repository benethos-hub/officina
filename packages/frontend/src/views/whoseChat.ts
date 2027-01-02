import type { Chat } from "../api/types";
import { usePersons } from "./persons";

/** Says whose chat it is. It says nothing to the one who owns it. */
export function useWhoseChat(): (chat: Pick<Chat, "opened_by_user">) => string | undefined {
  const { inside, isOther } = usePersons();
  return ({ opened_by_user: owner }) =>
    isOther(owner) ? `A chat of ${inside(owner)}` : undefined;
}
