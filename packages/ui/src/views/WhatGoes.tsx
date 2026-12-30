import type { Point } from "../api/types";
import { Gone } from "./Gone";
import "./memory.css";
import { PointInCard } from "./PointInCard";

interface Props {
  entries: Point[];
  /** The point had the place before. Another one took it. */
  hadPlace?: boolean;
}

/**
 * The entries that lose their place when a person puts a point to use, below the point.
 * When none of those that it speaks of is in use any more, they stand there as they are.
 */
export function WhatGoes({ entries, hadPlace = false }: Props) {
  if (entries.length === 0) return null;
  const goes = hadPlace ? "This one has its place now:" : "It would take the place of:";
  return (
    <div className="also">
      <p className="hint">
        {entries.some(isInUse) ? goes : "It speaks against this. No entry loses its place."}
      </p>
      {entries.map((one) => (
        <div key={one.id}>
          <PointInCard point={one} short />
          <Gone state={one.state} />
        </div>
      ))}
    </div>
  );
}

function isInUse({ state }: Point): boolean {
  return state === "in_use";
}
