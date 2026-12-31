// The files that go with a text. A file goes to the server before its text and waits there.

import type { FileOfText, FileTaken } from "../api/types";
import { post, postBytes } from "../api/post";
import type { FileAddresses } from "./files";

/** How many files go with one text. */
export const MOST_FILES = 10;

const PATH = "/api/files";

/** Hand the server a file under a name, and give the id that a text names it by. */
export async function sendFile(name: string, file: Blob): Promise<string> {
  const answer = await postBytes(`${PATH}/${encodeURIComponent(name)}`, file);
  return ((await answer.json()) as FileTaken).id;
}

/** Remove a file that waits for a text. One that no text names goes after a day anyway. */
export async function dropFile(id: string) {
  await post(`${PATH}/${encodeURIComponent(id)}`, undefined, "DELETE");
}

/** Where the server hands a file of a text out. An id names one version for good. */
export function addressesOfText({ id }: FileOfText): FileAddresses {
  const content = `${PATH}/${encodeURIComponent(id)}/content`;
  return { look: content, content };
}
