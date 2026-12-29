// The types of the server under short names. The file schema.ts is
// generated from the OpenAPI description of the server.

import type { components } from "./schema";

type Schemas = components["schemas"];

/** A project to enter. The server fills in what is left out. */
export type NewProject = Pick<Schemas["NewProject"], "name"> &
  Partial<Schemas["NewProject"]>;
export type Project = Schemas["Project"];
/** What changes in a project. The rest stays as it is. */
export type ProjectChange = Partial<Schemas["ProjectChange"]>;
/** Who decides on a matter of a project. */
export type Mode = Schemas["Mode"];
export type Note = Schemas["Note"];
export type Notice = Schemas["Notice"];
export type Run = Schemas["Run"];
/** The page can be newer than the server. What a server left out counts as null. */
export type RunOfThread = Omit<Schemas["RunOfThread"], New> &
  Partial<Pick<Schemas["RunOfThread"], New>>;
type New = "summary" | "folds_to" | "conversation";
export type Failure = Schemas["Failure"];
export type RunState = Schemas["RunState"];
export type Agent = Schemas["Agent"];
export type Event = Schemas["Event"];
export type Text = Schemas["Text"];
export type Thread = Schemas["Thread"];
export type WaitingForPerson = Schemas["WaitingForPerson"];

/** Sent by the live connection of a run alone, which OpenAPI does not describe. */
export interface AgentChanged {
  kind: "agent_changed";
  agent: Agent;
}

/** Something in the lists is new or changed. Sent by a live connection alone. */
export interface Change {
  what: "run" | "thread" | "project" | "waiting";
  run_id: string | null;
  thread_id: string | null;
  project_id: string | null;
}
