"""Where songs, results, settings, the engine runtime and downloaded weights are: the home folder, or one the user chose.

The home folder keeps only a note that names the other one. ``desktop/data-folder.cjs`` reads the same note.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Any, Callable

from . import home_move

CHOICE = "data-folder.json"
FOLDER_NAME = "tape-deck"
# Named one by one because the home folder of a checkout is the checkout. `.cache` is made again when needed.
_DATA = (
    "bin", ".config", ".runtime", "models", "outputs", "review", "music-library",
    "studio_settings.json", "tracks_index.json", "custom_presets.json",
)
_COPIED_ONLY = ("configs",)  # Tracked in a checkout.
_BLOCK = 4 * 1024 * 1024


class DataFolderError(home_move.HomeMoveError):
    """The data folder is not there, or cannot be moved. Nothing was changed."""


def _chosen(home: Path) -> Path | None:
    try:
        return Path(json.loads((home / CHOICE).read_text(encoding="utf-8"))["path"])
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise DataFolderError(f"Could not read {home / CHOICE}: {exc}") from exc


def data_folder(home: Path) -> Path:
    chosen = _chosen(home)
    if chosen is None:
        return home
    if not chosen.is_dir():
        # An empty folder instead would look as if all songs were lost, and would drop them from the index.
        raise DataFolderError(
            f'The songs and settings are in "{chosen}", which cannot be found. Connect that disk and start again, '
            f'or delete "{home / CHOICE}" to begin with an empty folder.'
        )
    return chosen


def describe(home: Path) -> dict[str, Any]:
    folder = data_folder(home)
    return {"path": str(folder), "home": str(home), "free": shutil.disk_usage(folder).free}


def _holds_data(folder: Path) -> bool:
    return any((folder / name).is_file() for name in ("studio_settings.json", "tracks_index.json"))


def _entries(folder: Path) -> list[Path]:
    return [folder / name for name in _DATA + _COPIED_ONLY if os.path.lexists(folder / name)]


def _walk(entry: Path) -> tuple[list[Path], list[Path], list[Path]]:
    """Folders, files and links below and including `entry`. Links are not followed."""
    if entry.is_symlink():
        return [], [], [entry]
    if entry.is_file():
        return [], [entry], []
    folders, files, links = [entry], [], []
    for where, dirnames, filenames in os.walk(entry):
        for name in dirnames + filenames:
            path = Path(where) / name
            if path.is_symlink():
                links.append(path)
            elif name in dirnames:
                folders.append(path)
            elif path.is_file():  # Not a socket or a pipe.
                files.append(path)
    return folders, files, links


def _copy_checked(source: Path, target: Path, advance: Callable[[int], None]) -> None:
    before, after = hashlib.sha256(), hashlib.sha256()
    with source.open("rb") as reader, target.open("xb") as writer:
        while block := reader.read(_BLOCK):
            writer.write(block)
            before.update(block)
            advance(len(block))
    shutil.copystat(source, target)
    with target.open("rb") as reader:
        while block := reader.read(_BLOCK):
            after.update(block)
            advance(0)
    if before.digest() != after.digest():
        raise DataFolderError(f"The copy of {source} differs from it")


def move(
    home: Path,
    target: Path,
    *,
    progress: Callable[[int, int], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> Path:
    """Copy everything to `target`, compare it, switch over, then delete it here. The engine must not run.

    A folder that already holds Tape Deck's data is used as it is, and this one is left alone. In a folder with other
    files a new one is made. Nothing changes here before the switch. Raises InterruptedError when cancelled.
    """
    home, old, target = home.resolve(), data_folder(home.resolve()).resolve(), target.expanduser().absolute()
    if target.is_dir():
        target = target.resolve()
        if target != home and not _holds_data(target) and any(target.iterdir()):
            target = target / FOLDER_NAME
    if target == old:
        return old
    if _holds_data(target):
        _choose(home, target)
        return target
    # The home folder itself may hold more than the data, e.g. a checkout or the log.
    if target != home and target.is_dir() and any(target.iterdir()):
        raise DataFolderError(f"The folder is not empty: {target}")
    if target != home and target.is_relative_to(old):
        raise DataFolderError("Choose a folder outside the current one")

    folders, files, links = [], [], []
    for entry in _entries(old):
        for found, more in zip((folders, files, links), _walk(entry)):
            found += more
    blocking = [path for path in _entries(target) if not (path.is_dir() and not path.is_symlink())] if target == home else []
    if blocking:
        raise DataFolderError(f"The folder is not empty: {blocking[0]}")
    # uv links the files of the runtime to its cache; copied one by one they would need twice the space.
    first: dict[tuple[int, int], Path] = {}
    sizes = {(info.st_dev, info.st_ino) if info.st_ino else path: info.st_size for path in files for info in [path.stat()]}
    total, done = sum(sizes.values()), 0

    def advance(count: int) -> None:
        nonlocal done
        if cancelled and cancelled():
            raise InterruptedError("Cancelled")
        done += count
        if progress:
            progress(done, total)

    made_target = not target.exists()
    target.mkdir(parents=True, exist_ok=True)
    made: list[Path] = []
    try:
        free = shutil.disk_usage(target).free
        if total > free:
            raise DataFolderError(f"Not enough space in {target}: {total / 1e9:.1f} GB needed, {free / 1e9:.1f} GB free")
        for folder in folders:
            copy = target / folder.relative_to(old)
            if not copy.exists():
                copy.mkdir(parents=True)
                made.append(copy)
        for path in files:
            copy, info = target / path.relative_to(old), path.stat()
            key = (info.st_dev, info.st_ino)
            made.append(copy)
            if info.st_nlink > 1 and key in first:
                try:
                    os.link(first[key], copy)
                    continue
                except OSError:
                    pass
            _copy_checked(path, copy, advance)
            first.setdefault(key, copy)
        for link in links:
            copy, goal = target / link.relative_to(old), os.readlink(link)
            if link.parent == old:
                goal = os.path.join(old, goal)  # Such as models -> ../shared
            made.append(copy)
            os.symlink(goal, copy, target_is_directory=link.is_dir())
        pairs = [(form, str(target)) for form in dict.fromkeys((os.path.abspath(old), os.path.realpath(old)))]
        home_move._rewrite_json_files(target, pairs)
        if home_move._rewrite_runtime(target / ".runtime", pairs):
            home_move._check_runtime(target / ".runtime")
        advance(0)
        _choose(home, target)
    except BaseException:
        if made_target:
            shutil.rmtree(target, ignore_errors=True)
        else:
            for path in reversed(made):
                try:
                    path.rmdir() if path.is_dir() and not path.is_symlink() else path.unlink()
                except OSError:
                    pass
        raise
    for entry in [*(p for p in _entries(old) if p.name not in _COPIED_ONLY), old / ".cache"]:
        if entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(entry, ignore_errors=True)
        else:
            entry.unlink(missing_ok=True)
    return target


def _choose(home: Path, folder: Path) -> None:
    if folder == home:
        (home / CHOICE).unlink(missing_ok=True)
    else:
        home_move._write_json_atomic(home / CHOICE, {"path": str(folder)})
