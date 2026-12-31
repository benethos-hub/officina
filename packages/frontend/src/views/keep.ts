import type { SettingsForAll } from "../api/types";

/** Keep a change of the settings for all projects. */
export type Keep = (change: Partial<SettingsForAll>) => Promise<void>;
