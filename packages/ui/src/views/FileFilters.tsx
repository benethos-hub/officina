import type { FileGroup, FilePage } from "../api/types";
import { PickFrom } from "../blocks/Filters";
import { countOf } from "../live/files";
import type { FileFilter } from "../live/files";

/** What a person picks beside the words of a search. */
export type PickedFiles = Omit<FileFilter, "text">;

/** Files of every kind, the newest first. Both pages with files begin so. */
export const ALL_FILES: PickedFiles = { group: null, order: "newest" };

const GROUPS: [FileGroup, string][] = [
  ["picture", "Pictures"],
  ["document", "Documents"],
  ["table", "Tables"],
  ["text", "Text and code"],
  ["other", "Others"],
];

interface Props {
  picked: PickedFiles;
  pick: (picked: PickedFiles) => void;
  /** What the server gave last. It counts what each kind would show. */
  page: FilePage;
}

/** Which files a list shows and in which order, at the end of the bar above it. */
export function FileFilters({ picked, pick, page }: Props) {
  return (
    <>
      <PickFrom<FileGroup | "all">
        label="Kind"
        choices={[
          { value: "all", label: "All kinds", count: countOf(page, null) },
          ...GROUPS.map(([value, label]) => ({ value, label, count: countOf(page, value) })),
        ]}
        picked={picked.group ?? "all"}
        pick={(value) => {
          pick({ ...picked, group: value === "all" ? null : value });
        }}
      />
      <PickFrom<PickedFiles["order"]>
        label="Order"
        choices={[
          { value: "newest", label: "Newest first" },
          { value: "name", label: "By name" },
        ]}
        picked={picked.order}
        pick={(order) => {
          pick({ ...picked, order });
        }}
      />
    </>
  );
}
