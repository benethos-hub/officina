// Long lists. The server gives them in pages, and a page of the interface shows them as one.

import type { ChatInList, ChatPage } from "../api/ahead";
import type {
  FilePage,
  Point,
  PointPage,
  ProjectFile,
  ThreadInPage,
  ThreadPage,
} from "../api/types";
import type { RemovedFile, RemovedPage } from "../api/removedFiles";
import type { SignInEntry, SignInPage } from "../api/users";
import { read } from "./loaded";

/** The most rows that the server gives at once. */
const AT_ONCE = 100;
/** How many rows it gives when nobody names a number. */
const UNNAMED = 20;

/**
 * Read the points of a run or of a thread to their end, the oldest first. Null when the
 * server does not know the run or the thread.
 */
export async function readPoints(
  path: string,
  signal: AbortSignal,
): Promise<Point[] | null> {
  const all: Point[] = [];
  let last = 0;
  for (;;) {
    const behind = last === 0 ? "" : `&after=${String(last)}`;
    const page = await read<Point[]>(`${path}?most=${String(AT_ONCE)}${behind}`, signal);
    if (page === null) return null;
    const further = page.filter(({ id }) => id > last);
    all.push(...further);
    last = all.at(-1)?.id ?? 0;
    // A server of an earlier version knows no pages. It gives the whole list each time.
    if (page.length !== AT_ONCE || further.length === 0) return all;
  }
}

/** How the server gives a kind of list, page by page. */
interface Paged<Page, Row> {
  rows: (page: Page) => Row[];
  /** What tells a row from the others. */
  id: (row: Row) => number | string;
  /** Whether the server has others behind these. */
  more: (page: Page) => boolean;
  /** How a request names the place where the next page begins. */
  behind: (rows: Row[]) => [name: string, value: string];
  /** A page with the rows of several. Its counts stay those of the first one. */
  joined: (first: Page, rows: Row[], more: boolean) => Page;
}

const POINTS: Paged<PointPage, Point> = {
  rows: ({ points }) => points,
  id: ({ id }) => id,
  more: ({ older }) => older,
  behind: (points) => ["after", String(points.at(-1)?.id)],
  joined: (first, points, older) => ({ ...first, points, older }),
};

const THREADS: Paged<ThreadPage, ThreadInPage> = {
  rows: ({ threads }) => threads,
  id: ({ id }) => id,
  more: ({ older }) => older,
  behind: (threads) => ["after", String(threads.at(-1)?.id)],
  joined: (first, threads, older) => ({ ...first, threads, older }),
};

/** Files can stand in the order of their names, so the server counts and names none. */
const FILES: Paged<FilePage, ProjectFile> = {
  rows: ({ files }) => files,
  id: ({ name }) => name,
  more: ({ more }) => more,
  behind: (files) => ["skip", String(files.length)],
  joined: (first, files, more) => ({ ...first, files, more }),
};

const REMOVED: Paged<RemovedPage, RemovedFile> = {
  rows: ({ files }) => files,
  id: ({ id }) => id,
  more: ({ more }) => more,
  behind: (files) => ["skip", String(files.length)],
  joined: (first, files, more) => ({ ...first, files, more }),
};

const SIGN_INS: Paged<SignInPage, SignInEntry> = {
  rows: ({ entries }) => entries,
  id: ({ number }) => number,
  more: ({ older }) => older,
  behind: (entries) => ["after", String(entries.at(-1)?.number)],
  joined: (first, entries, older) => ({ ...first, entries, older }),
};

const CHATS: Paged<ChatPage, ChatInList> = {
  rows: ({ chats }) => chats,
  id: ({ id }) => id,
  more: ({ older }) => older,
  behind: (chats) => ["after", String(chats.at(-1)?.id)],
  joined: (first, chats, older) => ({ ...first, chats, older }),
};

/**
 * Read the points of a project under a filter to their end, the newest first. The path
 * holds the filter.
 */
export function readEntries(path: string, signal: AbortSignal): Promise<PointPage | null> {
  return readOn(POINTS, path, signal, Infinity);
}

/** Read as many points of a project as `most` in the path says, the newest first. */
export const readSomePoints = readerOf(POINTS);

/** Read as many threads of a project as `most` in the path says, the newest first. */
export const readSomeThreads = readerOf(THREADS);

/** Read as many chats as `most` in the path says, the one with the newest text first. */
export const readSomeChats = readerOf(CHATS);

/** Read as many files of a project as `most` in the path says, in the order it names. */
export const readSomeFiles = readerOf(FILES);

/** Read as many removed files as `most` in the path says, the last removed first. */
export const readSomeRemoved = readerOf(REMOVED);

/** Read as much of the record of the sign-ins as `most` in the path says, the newest first. */
export const readSomeSignIns = readerOf(SIGN_INS);

/**
 * Make what reads a list up to the number that a path names. When it reads the same path
 * again, no row goes away because a new one came in front of it: it reads as many more.
 */
function readerOf<Page, Row>(kind: Paged<Page, Row>) {
  return async (path: string, signal: AbortSignal, before: Page | null = null) => {
    const had = before === null ? [] : kind.rows(before);
    const most = Math.max(mostIn(path), had.length);
    const page = await readOn(kind, path, signal, most);
    if (page === null) return null;
    const known = new Set(had.map(kind.id));
    const isKnown = (row: Row) => known.has(kind.id(row));
    const rows = kind.rows(page);
    // A new row behind the last known one took the place of a row that left the list.
    const came = rows.slice(0, rows.findLastIndex(isKnown) + 1).filter((row) => !isKnown(row));
    return readOn(kind, path, signal, rows.length + came.length, page);
  };
}

/** Read a list on from what is read of it, until it has so many rows or ends. */
async function readOn<Page, Row>(
  kind: Paged<Page, Row>,
  path: string,
  signal: AbortSignal,
  most: number,
  begun: Page | null = null,
): Promise<Page | null> {
  let page = begun;
  while (page === null || (kind.more(page) && kind.rows(page).length < most)) {
    const rows = page === null ? [] : kind.rows(page);
    const next = await read<Page>(
      partOf(path, most - rows.length, page === null ? undefined : kind.behind(rows)),
      signal,
    );
    if (next === null) return null;
    if (page === null) {
      page = next;
      continue;
    }
    // A list that changes meanwhile can give a row twice.
    const known = new Set(rows.map(kind.id));
    const further = kind.rows(next).filter((row) => !known.has(kind.id(row)));
    page = kind.joined(page, [...rows, ...further], kind.more(next) && further.length > 0);
  }
  return page;
}

/** How many rows a path asks for. */
function mostIn(path: string): number {
  const [, query] = path.split("?");
  return Number(new URLSearchParams(query).get("most") ?? UNNAMED);
}

/** The path of one part of a list: at most so many rows, behind those that are there. */
function partOf(path: string, most: number, behind?: [name: string, value: string]): string {
  const [address = "", query] = path.split("?");
  const asked = new URLSearchParams(query);
  asked.delete("most");
  if (most !== UNNAMED) asked.set("most", String(Math.min(most, AT_ONCE)));
  if (behind !== undefined) asked.set(...behind);
  const part = asked.toString();
  return part === "" ? address : `${address}?${part}`;
}
