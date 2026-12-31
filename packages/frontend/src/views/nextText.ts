import { useState } from "react";

/**
 * Keep what stands in the field for the next text of a talk. The third part puts a text
 * from elsewhere on the page into the field, below what stands there.
 */
export function useNextText(): [string, (text: string) => void, (more: string) => void] {
  const [text, setText] = useState("");
  function add(more: string) {
    setText((now) => (now.trim() === "" ? more : `${now.trimEnd()}\n\n${more}`));
  }
  return [text, setText, add];
}
