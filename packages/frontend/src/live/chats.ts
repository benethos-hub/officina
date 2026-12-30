// The chats: talks of a person with one agent, without a project.

import type { ChatAge, ChatInList, ChatPage } from "../api/ahead";
import type { Change } from "../api/types";
import { useLoaded } from "./loaded";
import type { Loaded } from "./loaded";
import { readSomeChats } from "./pages";

const PATH = "/api/chats";

/** Which chats a page asks for. */
export interface ChatFilter {
  /** Null for every time. */
  age: ChatAge | null;
  /** A part of the title. Empty for any title. */
  title: string;
  /** When the day of the person began. The server does not know their time zone. */
  dayBegan: string;
}

/** A text in a chat changes its place in the list, and a chat can leave for a project. */
function concerns(change: Change): boolean {
  return change.what === "thread" || (change.what === "run" && change.project_id === null);
}

/**
 * The chats under a filter, the one with the newest text first and at least `most` when
 * there are as many. The server filters, and it counts what each filter would show.
 */
export function useChatPage(filter: ChatFilter, most: number): Loaded<ChatPage> {
  const asked = new URLSearchParams();
  if (filter.age !== null) asked.set("age", filter.age);
  if (filter.title !== "") asked.set("title", filter.title);
  asked.set("day_began", filter.dayBegan);
  asked.set("most", String(most));
  return useLoaded<ChatPage>(`${PATH}?${asked.toString()}`, concerns, {
    read: readSomeChats,
  });
}

/** How many chats the bar lists. */
const IN_BAR = 5;

/**
 * The few chats with the newest texts, for the bar, or null before the load. It stays null
 * with a server that knows no chats, and a page leaves out what leads to them then.
 */
export function useNewestChats(): ChatInList[] | null {
  const path = `${PATH}?most=${String(IN_BAR)}`;
  return useLoaded<ChatPage>(path, concerns, { keep: true }).data?.chats ?? null;
}

/** When the day of the person began, as the server reads a time. */
export function dayBegan(now = new Date()): string {
  const began = new Date(now);
  began.setHours(0, 0, 0, 0);
  return began.toISOString();
}
