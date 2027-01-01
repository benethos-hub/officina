// What a person attaches to a project, in the words of its two pages.

import type { IconName } from "../blocks/Icon";
import type { Attached } from "./address";

export const WORDS: Record<Attached, { page: string; one: string; icon: IconName }> = {
  files: { page: "Files", one: "file", icon: "files" },
  links: { page: "Links", one: "link", icon: "link" },
};

/** So many of one kind, as "2 links". */
export function sayMany(count: number, kind: Attached): string {
  const { one } = WORDS[kind];
  return count === 1 ? `1 ${one}` : `${count.toLocaleString()} ${one}s`;
}
