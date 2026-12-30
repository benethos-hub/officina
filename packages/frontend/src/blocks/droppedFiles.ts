import { useEffect, useRef, useState } from "react";

type Take = (files: File[]) => void;

/** The fields of the page that deal with files. A drop belongs to the newest one. */
const fields: object[] = [];

function hasFiles(event: DragEvent): boolean {
  return event.dataTransfer?.types.includes("Files") === true;
}

/**
 * Take files that are dropped anywhere on the page, and say while some are held over it.
 *
 * A browser opens a file that a page does not take, and the page is gone. So a field
 * that takes none stops the drop too. Without a field that calls this the page is as
 * before.
 */
export function useDroppedFiles(take: Take | undefined, on: boolean): boolean {
  const [over, setOver] = useState(false);
  const newest = useRef(take);
  useEffect(() => {
    newest.current = take;
  });
  useEffect(() => {
    if (!on) return undefined;
    const mine = {};
    fields.push(mine);
    const isMine = (event: DragEvent) => hasFiles(event) && fields.at(-1) === mine;
    const onOver = (event: DragEvent) => {
      if (!isMine(event)) return;
      event.preventDefault();
      setOver(true);
    };
    const onLeave = (event: DragEvent) => {
      // The files left the window, not only one part of the page.
      if (!(event.relatedTarget instanceof Node)) setOver(false);
    };
    const onDrop = (event: DragEvent) => {
      if (!isMine(event)) return;
      event.preventDefault();
      setOver(false);
      newest.current?.([...(event.dataTransfer?.files ?? [])]);
    };
    window.addEventListener("dragover", onOver);
    window.addEventListener("dragleave", onLeave);
    window.addEventListener("drop", onDrop);
    return () => {
      fields.splice(fields.indexOf(mine), 1);
      window.removeEventListener("dragover", onOver);
      window.removeEventListener("dragleave", onLeave);
      window.removeEventListener("drop", onDrop);
    };
  }, [on]);
  return over;
}
