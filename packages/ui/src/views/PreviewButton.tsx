import type { ProjectFile } from "../api/types";
import { Button } from "../blocks/Button";
import { previewOf } from "./fileKind";

interface Props {
  file: ProjectFile;
  /** What a screen reader says that the button shows. Left out, it is the name. */
  what?: string;
  open: () => void;
}

/** The button for the preview of a file. No page can show some files, and then there is none. */
export function PreviewButton({ file, what = file.name, open }: Props) {
  if (previewOf(file.kind) === null) return null;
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
