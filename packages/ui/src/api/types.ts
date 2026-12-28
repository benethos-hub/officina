// The types of the server under short names. The file schema.ts is
// generated from the OpenAPI description of the server.

import type { components } from "./schema";

type Schemas = components["schemas"];

export type Run = Schemas["Run"];
export type RunState = Schemas["RunState"];
export type Event = Schemas["Event"];
export type Text = Schemas["Text"];
