"""The files that the agents of a run read which have no workplace.

They are the files at the start of the run, without their history. No agent
changes them.
"""

from __future__ import annotations

from pathlib import Path
from uuid import UUID, uuid4

from benethos_officina_worker.copies.branches import CommitGoneError, clone_files
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.folders import remove_folder
from benethos_officina_worker.copies.git import GitError


def files_of(
    run_id: UUID, folder: Path, source: Path, commit: str, place: str | None = None
) -> Path:
    """Return the folder with the files of a run. Make it when it is not there.

    ``place`` is where the branches of a remote lie in ``source``.
    """
    files = _place(folder, run_id)
    if files.is_dir():
        return files
    # A worker that is lost in the middle leaves nothing that looks whole.
    unfinished = files.with_name(f"{files.name}.{uuid4().hex}")
    try:
        clone_files(source, unfinished, commit, place)
        unfinished.rename(files)
    except CommitGoneError as error:
        raise CopyError(str(error)) from None
    except GitError:
        raise CopyError("The files of the repository could not be copied.") from None
    except OSError:
        # Another worker can have been faster.
        if not files.is_dir():
            raise CopyError(
                "The files of the repository could not be copied."
            ) from None
    finally:
        if unfinished.exists():
            remove_folder(unfinished)
    return files


def remove_files_of(run_id: UUID, folder: Path) -> None:
    """Remove the files of a run. To do it twice does no harm.

    Raise ``OSError`` when something is left over.
    """
    files = _place(folder, run_id)
    # A part of the files must not look like all of them.
    removed = files.with_suffix(".removed")
    if files.is_dir():
        files.rename(removed)
    if removed.exists():
        remove_folder(removed)


def _place(folder: Path, run_id: UUID) -> Path:
    return folder / f"{run_id}.reading"
