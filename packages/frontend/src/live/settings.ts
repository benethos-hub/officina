// What holds for all projects.

import type { KeptSettings, SettingsForAll } from "../api/types";
import { post } from "../api/post";
import { useLoaded } from "./loaded";
import type { Loaded } from "./loaded";

const PATH = "/api/settings";

/** The most characters of the writing rules, as for the instructions of a project. */
export const MAX_RULES = 4_000;
/** The most characters of the language of the answers. It is a word or two. */
export const MAX_LANGUAGE = 60;

/**
 * The settings for all projects. The server tells no change of them. So a page that
 * changed them gives a new `stand`.
 */
export function useSettings(stand: number): Loaded<KeptSettings> {
  return useLoaded<KeptSettings>(PATH, nothing, { stand });
}

function nothing(): boolean {
  return false;
}

/**
 * Keep the settings. The server takes all of them at once. It knows itself who changes
 * them and takes no name of a user, so nothing else goes along.
 */
export async function keepSettings(settings: SettingsForAll) {
  const { writing_rules, answer_language, new_project } = settings;
  await post(PATH, { writing_rules, answer_language, new_project }, "PUT");
}
