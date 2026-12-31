// The files of a project.

import { post, postBytes } from "../api/post";
import type {
  Change,
  FileGroup,
  FileOrder,
  FilePage,
  FileSide,
  Project,
  ProjectFile,
} from "../api/types";
import { useLoaded } from "./loaded";
import type { Loaded, Options } from "./loaded";
import { readSomeFiles } from "./pages";

/** The most bytes of one file, by the contract of the server. */
export const MAX_FILE = 20_000_000;
/** The most bytes of all versions of all files of a project together. */
export const MAX_ALL = 1_000_000_000;

function pathOf(projectId: string, name: string): string {
  return `/api/projects/${encodeURIComponent(projectId)}/files/${encodeURIComponent(name)}`;
}

/** The path of the files of one side. They come in pages. */
function pathOfSide(projectId: string, side: FileSide): string {
  return `/api/projects/${encodeURIComponent(projectId)}/${side}`;
}

/**
 * On which side a file stands. The first save of a name decides that. A server of an
 * earlier version does not say it, and who saved the newest version is the best guess then.
 */
export function sideOf(file: ProjectFile): FileSide {
  return file.belongs_to ?? (file.run_id === null ? "attachments" : "results");
}

/** Which files a list shows and in which order. */
export interface FileFilter {
  /** Words that all stand in the name, or in the title of the thread that saved it. */
  text: string;
  /** Null for every kind. */
  group: FileGroup | null;
  order: FileOrder;
}

/**
 * The files of one side under a filter, each with its newest version, and at least `most`
 * when there are as many. The server filters, and it counts what each kind would show.
 */
export function useFilePage(
  projectId: string,
  side: FileSide,
  { text, group, order }: FileFilter,
  most: number,
): Loaded<FilePage> {
  const asked = new URLSearchParams();
  if (text !== "") asked.set("text", text);
  if (group !== null) asked.set("group", group);
  if (order !== "newest") asked.set("order", order);
  asked.set("most", String(most));
  const path = `${pathOfSide(projectId, side)}?${asked.toString()}`;
  return useLoaded<FilePage>(path, ofProject(projectId), { read: readSomeFiles });
}

/** How many files fit the words of a list and are of a kind. Null stands for every kind. */
export function countOf({ by_group: counts }: FilePage, group: FileGroup | null): number {
  if (group !== null) return counts[group];
  return Object.values(counts).reduce((sum, count) => sum + count, 0);
}

/**
 * How many files a person gave that fit these words, or null before the first load. Without
 * words nothing is asked.
 */
export function useCountOfFitting(projectId: string, words: string | null): number | null {
  const asked = new URLSearchParams({ text: words ?? "", most: "1" });
  const path = `${pathOfSide(projectId, "attachments")}?${asked.toString()}`;
  const { data } = useLoaded<FilePage>(words === null ? null : path, ofProject(projectId));
  return data === null ? null : countOf(data, null);
}

/**
 * How many files a project has on one side, or null before the first load. The number at a
 * tab begins with the one that was there last. See `keep`.
 */
export function useCountOfFiles(
  projectId: string,
  side: FileSide,
  options?: Pick<Options<FilePage>, "keep">,
): number | null {
  // The least that the server gives is one file. It counts all of them.
  const path = `${pathOfSide(projectId, side)}?most=1`;
  return useLoaded<FilePage>(path, ofProject(projectId), options).data?.total ?? null;
}

/**
 * How many files of a person, links and folders a project has, or null before the first
 * load of the number of files.
 */
export function useCountOfAttachments(project: Project): number | null {
  const { id, links = [], folders = [] } = project;
  const files = useCountOfFiles(id, "attachments", { keep: true });
  return files === null ? null : files + links.length + folders.length;
}

/** Every version of one file, the newest first, or null before the first load. */
export function useVersions(projectId: string, name: string): ProjectFile[] | null {
  return useLoaded<ProjectFile[]>(pathOf(projectId, name), ofProject(projectId)).data;
}

/**
 * The newest version of the file with this name, on either side. Undefined when there is none
 * and as long as the server did not answer. Without a name nothing is asked.
 */
export function useFileNamed(projectId: string, name: string | null): ProjectFile | undefined {
  const path = name === null ? null : pathOf(projectId, name);
  const { data, unknown } = useLoaded<ProjectFile[]>(path, ofProject(projectId));
  const newest = unknown ? undefined : data?.[0];
  // What was loaded for another name stays until the answer is there.
  return newest?.name === name ? newest : undefined;
}

/** A change of the files arrives as a change of their project. */
function ofProject(projectId: string) {
  return (change: Change) => change.what === "project" && change.project_id === projectId;
}

/** What a page needs of a version of a file to show it. */
export type ShownFile = Pick<ProjectFile, "name" | "kind" | "size"> & {
  /** Left out for a file that has no versions, as one of a repository. */
  version?: number;
};

/** Where the server hands a version of a file out. */
export interface FileAddresses {
  /** The address under which a page shows it. */
  look: string;
  /** The address of the download. */
  content: string;
}

/** Both addresses of a version of a file of a project. */
export function addressesOf(projectId: string, file: ProjectFile): FileAddresses {
  return { look: lookAddress(projectId, file), content: contentAddress(projectId, file) };
}

/** The address that hands one version of a file out as a download. */
export function contentAddress(projectId: string, file: ProjectFile): string {
  return `${pathOf(projectId, file.name)}/content?version=${String(file.version)}`;
}

/**
 * The address under which a page shows a version of a file. A browser shows an address that
 * it knows without asking again. A name that was removed begins with version 1 once more,
 * so the time of saving tells the two apart.
 */
export function lookAddress(projectId: string, file: ProjectFile): string {
  return `${contentAddress(projectId, file)}&saved=${encodeURIComponent(file.saved_at)}`;
}

/**
 * Save a file under a name. A name that exists gets its next version. The server refuses
 * it when the name belongs to the other side.
 */
export async function saveFile(
  projectId: string,
  name: string,
  content: Blob,
  side: FileSide,
) {
  await postBytes(`${pathOf(projectId, name)}?belongs_to=${side}`, content);
}

/** Remove a file with all its versions. */
export async function removeFile(projectId: string, name: string) {
  await post(pathOf(projectId, name), undefined, "DELETE");
}
