// The small search over projects and threads.

import type { FoundWithChats } from "../api/ahead";
import { useLoaded } from "./loaded";

/**
 * What the search finds for a text, or null before the first answer.
 *
 * The text is not empty. The server looks at the names and descriptions of
 * projects and at the titles of threads and of chats. While another text loads, what was
 * found before stays.
 */
export function useFound(text: string): FoundWithChats | null {
  const asked = new URLSearchParams({ text });
  return useLoaded<FoundWithChats>(`/api/search?${asked.toString()}`, () => false).data;
}
