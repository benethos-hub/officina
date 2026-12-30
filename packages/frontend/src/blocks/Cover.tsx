import { useLayoutEffect, useRef } from "react";
import type { ReactNode } from "react";

import { useTabNameAbove } from "./tabTitle";
import "./card.css";
import "./cover.css";

interface Props {
  title: string;
  /** A sentence below the title that says what happened. */
  lead?: ReactNode;
  children: ReactNode;
}

/**
 * Hides the whole page, also a window that is open above it. Nobody reads there what stood on
 * the page, and nothing in it takes a key. The page itself stays as it is, with every text
 * that was not sent. A person cannot close the cover. It goes when it is no longer drawn.
 */
export function Cover({ title, lead, children }: Props) {
  const own = useRef<HTMLDialogElement>(null);
  useTabNameAbove(title);
  // Before the browser draws it, so that the page is not seen in between.
  useLayoutEffect(() => {
    const { current } = own;
    if (current !== null) show(current);
    // To close it gives the focus back to where it was in the page.
    return () => current?.close();
  }, []);
  return (
    <dialog
      ref={own}
      className="cover"
      aria-label={title}
      onCancel={(cancelled) => {
        cancelled.preventDefault();
      }}
      onClose={({ currentTarget }) => {
        // A browser can close it on a second Escape without a question.
        if (currentTarget.isConnected && !currentTarget.open) show(currentTarget);
      }}
    >
      <section className="card" aria-label={title}>
        <h2>{title}</h2>
        {lead !== undefined && <p className="lead">{lead}</p>}
        {children}
      </section>
    </dialog>
  );
}

/** The browser gives the focus to the first part that can take it, which can be a form. */
function show(cover: HTMLDialogElement) {
  cover.showModal();
  cover.querySelector<HTMLElement>("input, select, textarea, button[type=submit]")?.focus();
}
