import { useEffect, useRef, useState } from "react";

import { RefusedError } from "../api/post";
import type { HeldFile } from "../blocks/FileAtField";
import type { FilesOfField } from "../blocks/TextField";
import { useFilePlace } from "../live/filePlaces";
import { MAX_FILE } from "../live/files";
import { MOST_FILES, dropFile, sendFile } from "../live/textFiles";
import { endingOf, fittingName, whyNot } from "./fileName";
import { saySize } from "./size";

/** The kinds of pictures that the page shows small at the field. */
const PICTURES = ["image/png", "image/jpeg", "image/gif", "image/webp"];
/** The name that a browser gives a picture from the clipboard. */
const FROM_CLIPBOARD = /^image\.[a-z]+$/;

/** A file at a field, with the id that the server gave it. */
interface Held extends HeldFile {
  taken: string | null;
}

export interface FilesOfText {
  /** What the field needs to show the files and to take new ones. */
  field: FilesOfField;
  /** The ids of the files that are at the server, in the order of their cards. */
  ids: string[];
  /** The text went. The files belong to it now, and the field is empty. */
  sent: () => void;
}

export interface FilesInProject extends FilesOfText {
  /** What becomes of the files that are held. The field says it below. */
  about: string | undefined;
}

const ON_DISK =
  "The files of this project lie on a disk, and the server cannot write there. No file can go along.";

/**
 * Keep the files that go with a text in a project, or outside of one with null. In a
 * project they become attachments, and the field says so once a file is there. A
 * project with its files on a disk takes none.
 */
export function useFilesIn(projectId: string | null): FilesInProject {
  const place = useFilePlace(projectId);
  const files = useFilesOfText(place === "disk" ? ON_DISK : undefined);
  const some = projectId !== null && files.field.held.length > 0;
  return { ...files, about: some ? "The files become attachments of the project." : undefined };
}

let count = 0;

/**
 * Keep the files that go with a text. Each one goes to the server as soon as it comes,
 * and the text names the ids. `none` says why no file can go along here.
 */
export function useFilesOfText(none?: string): FilesOfText {
  const [held, setHeld] = useState<Held[]>([]);
  // A file that was taken away while it was on its way is removed when it is there.
  const away = useRef(new Set<string>());
  const pictures = useRef(new Map<string, string>());

  useEffect(() => {
    const made = pictures.current;
    return () => {
      for (const address of made.values()) URL.revokeObjectURL(address);
    };
  }, []);

  function stand(id: string, change: Partial<Held>) {
    setHeld((now) => now.map((one) => (one.id === id ? { ...one, ...change } : one)));
  }

  async function send(id: string, name: string, file: File) {
    try {
      const taken = await sendFile(name, file);
      if (away.current.has(id)) void dropFile(taken).catch(() => undefined);
      else stand(id, { taken, stands: "there" });
    } catch (error) {
      const refused =
        error instanceof RefusedError ? error.message : "The server cannot be reached.";
      stand(id, { stands: { refused } });
    }
  }

  function add(files: File[]) {
    const all = [...held];
    const added: Held[] = [];
    for (const file of files) {
      count += 1;
      const id = String(count);
      const name = freeName(nameFor(file, new Date()), all.map((one) => one.name));
      const refused = whyNotTaken(file, name, all.length);
      const one: Held = {
        id,
        name,
        about: saySize(file.size),
        stands: refused === null ? "sending" : { refused },
        taken: null,
      };
      if (PICTURES.includes(file.type)) {
        one.picture = URL.createObjectURL(file);
        pictures.current.set(id, one.picture);
      }
      all.push(one);
      added.push(one);
      if (refused === null) void send(id, name, file);
    }
    // A file that arrived at the server meanwhile keeps how it stands.
    setHeld((now) => [...now, ...added]);
  }

  function forget(id: string) {
    const picture = pictures.current.get(id);
    if (picture !== undefined) URL.revokeObjectURL(picture);
    pictures.current.delete(id);
  }

  function remove(id: string) {
    const one = held.find((other) => other.id === id);
    if (one === undefined) return;
    if (one.taken !== null) void dropFile(one.taken).catch(() => undefined);
    else away.current.add(id);
    forget(id);
    setHeld((now) => now.filter((other) => other.id !== id));
  }

  return {
    field: none === undefined ? { held, add, remove } : { held, add, remove, none },
    ids: held.flatMap((one) => (one.taken === null ? [] : [one.taken])),
    sent: () => {
      for (const one of held) forget(one.id);
      setHeld([]);
    },
  };
}

/** Why a file does not go to the server, or null when it does. */
function whyNotTaken(file: File, name: string, before: number): string | null {
  if (before >= MOST_FILES) return `At most ${String(MOST_FILES)} files go with a text.`;
  if (endingOf(name) === "") return "Its name has no ending, such as .pdf.";
  // The card says the size of the file beside this, so the limit alone is enough here.
  return whyNot(name) ?? (file.size > MAX_FILE ? `A file has at most ${saySize(MAX_FILE)}.` : null);
}

/**
 * The name that a file gets at the server. A picture from the clipboard has none of its
 * own, so it gets one with the time. Every other name is brought into the form that the
 * server takes.
 */
export function nameFor(file: File, now: Date): string {
  if (file.name !== "" && !FROM_CLIPBOARD.test(file.name)) return fittingName(file.name);
  const two = (value: number) => String(value).padStart(2, "0");
  const day = [now.getFullYear(), two(now.getMonth() + 1), two(now.getDate())].join("-");
  const time = `${two(now.getHours())}${two(now.getMinutes())}`;
  const ending = file.type.replace(/^image\//, "").replace("jpeg", "jpg");
  return `picture-${day}-${time}.${ending === "" ? "png" : ending}`;
}

/** A name that none of the others has: the given one, or it with a number before its ending. */
export function freeName(name: string, taken: string[]): string {
  if (!taken.includes(name)) return name;
  const at = name.lastIndexOf(".");
  const [word, ending] = at < 0 ? [name, ""] : [name.slice(0, at), name.slice(at)];
  for (let number = 2; ; number += 1) {
    const next = `${word}-${String(number)}${ending}`;
    if (!taken.includes(next)) return next;
  }
}
