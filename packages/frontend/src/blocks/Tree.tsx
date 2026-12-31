import { useId, useState } from "react";
import type { ReactNode } from "react";

import { Icon } from "./Icon";
import "./card.css";
import "./tree.css";

interface TreeProps {
  /** What the tree holds, for a screen reader. */
  label: string;
  /** The entries of the top: folders, files and notes. */
  children: ReactNode;
}

/** Folders and files below each other. A folder opens and shows what is in it. */
export function Tree({ label, children }: TreeProps) {
  return (
    <ul className="tree card" aria-label={label}>
      {children}
    </ul>
  );
}

interface FolderProps {
  name: string;
  /** What is in it. It is made when the folder opens for the first time, and stays. */
  children: ReactNode;
}

/** A folder of a tree. It is closed at first. */
export function TreeFolder({ name, children }: FolderProps) {
  const [open, setOpen] = useState(false);
  const [wasOpened, setWasOpened] = useState(false);
  const inside = useId();
  return (
    <li>
      <button
        type="button"
        className="treefolder"
        aria-expanded={open}
        aria-controls={inside}
        onClick={() => {
          setOpen(!open);
          setWasOpened(true);
        }}
      >
        <Icon name="folder" />
        <span className="treename">{name}</span>
      </button>
      <ul id={inside} aria-label={name} hidden={!open}>
        {wasOpened && children}
      </ul>
    </li>
  );
}

interface FileProps {
  /** A small sign before the name. */
  sign?: ReactNode;
  name: ReactNode;
  /** A few words behind the name, as its size. */
  about?: ReactNode;
  /** What can be done with it: small buttons and links. */
  tools?: ReactNode;
  /** What belongs to the file and stands outside the row, as a window that is open. */
  children?: ReactNode;
}

/** A file of a tree. */
export function TreeFile({ sign, name, about, tools, children }: FileProps) {
  return (
    <li className="treefile">
      {sign}
      <span className="treename">{name}</span>
      {about !== undefined && <small>{about}</small>}
      {tools !== undefined && <span className="treetools">{tools}</span>}
      {children}
    </li>
  );
}

/** A line in the place of entries: that they load, or that some are not shown. */
export function TreeNote({ children }: { children: ReactNode }) {
  return <li className="treenote">{children}</li>;
}
