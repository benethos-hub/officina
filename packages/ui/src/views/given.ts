// What a model gave a tool of the memory. The server stores it as text.

import type { Point } from "../api/types";
import { KINDS } from "./kinds";

export type Given = Record<string, unknown>;

/** Read the arguments of a call. Null stands for what is cut off or is no object. */
export function read(text: string): Given | null {
  try {
    const given: unknown = JSON.parse(text);
    return typeof given === "object" && given !== null ? (given as Given) : null;
  } catch {
    return null;
  }
}

/** A text of the arguments, or null when there is none or an empty one. */
export function textIn(given: Given, name: string): string | null {
  const value = given[name];
  return typeof value === "string" && value !== "" ? value : null;
}

/** A model can write a number as a text. The agent takes both. */
export function numberIn(given: Given, name: string): number | null {
  return toNumber(given[name]);
}

export function numbersIn(given: Given, name: string): number[] {
  const values = given[name];
  if (!Array.isArray(values)) return [];
  return values.map(toNumber).filter((number) => number !== null);
}

function toNumber(value: unknown): number | null {
  const number = typeof value === "string" ? Number(value) : value;
  return typeof number === "number" && Number.isInteger(number) ? number : null;
}

export function kindIn(given: Given): Point["kind"] | null {
  const kind = textIn(given, "kind");
  return kind !== null && isKind(kind) ? kind : null;
}

export function isKind(kind: string): kind is Point["kind"] {
  return Object.hasOwn(KINDS, kind);
}

export function evidenceIn(given: Given): Point["evidence"] {
  const all = given.evidence;
  return Array.isArray(all) ? all.filter(isEvidence) : [];
}

function isEvidence(one: unknown): one is Point["evidence"][number] {
  if (typeof one !== "object" || one === null) return false;
  const { sort, text } = one as Given;
  return typeof text === "string" && ["file", "commit", "run", "words"].includes(String(sort));
}
