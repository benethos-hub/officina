import { Button } from "../blocks/Button";
import type { ShownFile } from "../live/files";
import { previewOf } from "./fileKind";

interface Props {
  file: ShownFile;
  /** What a screen reader says that the button shows. Left out, it is the name. */
  what?: string;
  /** Offer it also for a file whose kind nobody knows. It is tried as a text. */
  unknownAsText?: boolean;
  open: () => void;
}

/** The button for the preview of a file. No page can show some files, and then there is none. */
export function PreviewButton({ file, what = file.name, unknownAsText, open }: Props) {
  if (previewOf(file.kind, unknownAsText) === null) return null;
  return (
    <Button
      small
      icon="preview"
      aria-label={`Preview ${what}`}
      aria-haspopup="dialog"
      onClick={open}
    >
      Preview
    </Button>
  );
}
