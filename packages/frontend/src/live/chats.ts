// The chats: talks of a person with one agent, without a project.

import { post } from "../api/post";
import type {
  Change,
  Chat,
  ChatAge,
  ChatPage,
  MoveOfChat,
  Thread,
} from "../api/types";
import { useLoaded } from "./loaded";
import type { Loaded } from "./loaded";
import { readSomeChats } from "./pages";

const PATH = "/api/chats";

/** The chats of the user, or those that others have shared with them. */
export type Whose = "own" | "shared";

/** Which chats a page asks for. */
export interface ChatFilter {
  whose: Whose;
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
  // Without it the server gives the own ones, as the bar asks for them.
  if (filter.whose === "shared") asked.set("whose", filter.whose);
  if (filter.age !== null) asked.set("age", filter.age);
  if (filter.title !== "") asked.set("title", filter.title);
  asked.set("day_began", filter.dayBegan);
  asked.set("most", String(most));
  return useLoaded<ChatPage>(`${PATH}?${asked.toString()}`, concerns, {
    read: readSomeChats,
  });
}

/** How many chats each pick of whose would show under the title that was given. */
export function countsByWhose(page: ChatPage): Record<Whose, number> {
  return page.by_whose;
}

/** How many chats the bar lists. */
const IN_BAR = 5;

/** The few chats with the newest texts, for the bar. */
export function useNewestChats(): Loaded<ChatPage> {
  const path = `${PATH}?most=${String(IN_BAR)}`;
  return useLoaded<ChatPage>(path, concerns, { keep: true });
}

/** When the day of the person began, as the server reads a time. */
export function dayBegan(now = new Date()): string {
  const began = new Date(now);
  began.setHours(0, 0, 0, 0);
  return began.toISOString();
}

/** The most characters of a title. */
export const MAX_TITLE = 80;
/** The most characters of a text, as for a task. */
export const MAX_TEXT = 16_000;

/** The address of one chat in the API. */
export function apiPathOfChat(id: string): string {
  return `${PATH}/${encodeURIComponent(id)}`;
}

/**
 * One chat with its runs. The server tells no change of a title, so a page that changed
 * it gives a new `stand`. A chat that went into a project is no chat any more.
 */
export function useChat(id: string | null, stand: number): Loaded<Chat> {
  return useLoaded<Chat>(
    id === null ? null : apiPathOfChat(id),
    (change: Change) => change.thread_id === id,
    { stand },
  );
}

/** A text with the ids of the files that go with it. Without a file it names none. */
function bodyOf(text: string, files: string[]) {
  return files.length === 0 ? { text } : { text, attachments: files };
}

/** Begin a chat with its first text, and give its id. */
export async function beginChat(text: string, files: string[]): Promise<string> {
  const answer = await post(PATH, bodyOf(text, files));
  return ((await answer.json()) as Pick<Chat, "id">).id;
}

/** Send the next text. It waits while the agent still answers. */
export async function writeInChat(id: string, text: string, files: string[]) {
  await post(`${apiPathOfChat(id)}/runs`, bodyOf(text, files));
}

export async function renameChat(id: string, title: string) {
  await post(apiPathOfChat(id), { title }, "PATCH");
}

/**
 * Take a chat into a project. It becomes a thread there with the id that it has, and
 * there is no way back. The server refuses it while a run of the chat works or waits.
 */
export async function moveChat(id: string, to: MoveOfChat): Promise<Thread> {
  const answer = await post(`${apiPathOfChat(id)}/move`, to);
  return (await answer.json()) as Thread;
}
