import type { Point } from "../api/types";
import { losesPlace } from "../live/memory";
import { Gone } from "./Gone";
import "./memory.css";
import { PointInCard } from "./PointInCard";

interface Props {
  entries: Point[];
  /** The point had the place before. Another one took it. */
  hadPlace?: boolean;
}

/**
 * What loses its place when a person puts a point to use, below the point. That can also be
 * an offer. When nothing does, the entries that it speaks of stand there as they are.
 */
export function WhatGoes({ entries, hadPlace = false }: Props) {
  if (!entries.some(losesPlace)) {
    return <Named words="It speaks against this. No entry loses its place." points={entries} />;
  }
  const inUse = entries.filter((one) => one.state === "in_use");
  const also = inUse.length > 0 ? "also " : "";
  return (
    <>
      <Named
        words={hadPlace ? "This one has its place now:" : "It would take the place of:"}
        points={inUse}
      />
      <Named
        words={`It would ${also}take the place of this one. Nobody has decided on that yet:`}
        points={entries.filter((one) => one.state === "offered")}
      />
    </>
  );
}

function Named({ words, points }: { words: string; points: Point[] }) {
  if (points.length === 0) return null;
  return (
    <div className="also">
      <p className="hint">{words}</p>
      {points.map((one) => (
        <div key={one.id}>
          <PointInCard point={one} short />
          <Gone state={one.state} />
        </div>
      ))}
    </div>
  );
}
