// The forms of what the server is to give for the settings for all projects, the chats
// and the files at a text. The description of the API does not hold them yet. The pages
// are built on these forms first. When the description holds them, the types come from
// schema.ts as the others do, and this file goes.

/** The two texts that hold for all projects. */
export interface Settings {
  /** Every agent gets them. */
  writing_rules: string;
  /** Only an agent that a person talks to gets it. */
  answer_language: string;
}
