// The small search over projects and threads.

import type { Found } from "../api/types";
import { useLoaded } from "./loaded";
import type { Loaded } from "./loaded";

/**
 * What the search finds for a text, or null before the first answer.
 *
 * The text is not empty. The server looks at the names and descriptions of
 * projects and at the titles of threads and of chats. While another text loads, what was
 * found before stays.
 */
export function useFound(text: string): Loaded<Found> {
  const asked = new URLSearchParams({ text });
  return useLoaded<Found>(`/api/search?${asked.toString()}`, () => false);
}
