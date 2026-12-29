"""Where songs, results, settings, the engine runtime and downloaded weights are: the home folder, or one the user chose.

The home folder keeps only a note that names the other one. ``desktop/data-folder.cjs`` reads the same note.
"""

from __future__ import annotations

import contextlib
import errno
import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Any, Callable, Iterator

from . import home_move

CHOICE = "data-folder.json"
LOCK = "data-folder.lock"
# In a folder where a copy or a deletion is under way, with the names of what is not (or no longer) data there. The
# next move removes those, so one that was killed leaves nothing behind.
MARKER = "data-move.json"
FOLDER_NAME = "tape-deck"
# Named one by one because the home folder of a checkout is the checkout.
_DATA = (
    "bin", ".config", ".runtime", "models", "outputs", "review", "music-library",
    "studio_settings.json", "tracks_index.json", "custom_presets.json",
)
_COPIED_ONLY = ("configs",)  # Tracked in a checkout.
_CACHE = ".cache"  # Made again when needed.
_BLOCK = 4 * 1024 * 1024
_SLOTS = 1000

Progress = Callable[[str, int, int], None]


class DataFolderError(home_move.HomeMoveError):
    """`key` names the text of the app for it (data.error.*), with `values` to fill in."""

    def __init__(self, key: str, text: str, **values: Any):
        super().__init__(text)
        self.key, self.values = f"data.error.{key}", {name: str(value) for name, value in values.items()}


def _chosen(home: Path) -> Path | None:
    try:
        return Path(json.loads((home / CHOICE).read_text(encoding="utf-8"))["path"])
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise DataFolderError("unreadable", f"Could not read {home / CHOICE}: {exc}", file=home / CHOICE) from exc


def data_folder(home: Path) -> Path:
    chosen = _chosen(home)
    if chosen is None:
        return home
    if not chosen.is_dir():
        # An empty folder instead would look as if all songs were lost, and would drop them from the index.
        raise DataFolderError(
            "offline",
            f'The songs and settings are in "{chosen}", which cannot be found. Connect that disk and start again, '
            f'or delete "{home / CHOICE}" to begin with an empty folder.',
            path=chosen,
        )
    return chosen


def need_weights(folder: Path) -> None:
    """A folder the user chose is never made here: below the place of a missing disk it would fill the wrong one."""
    if not folder.is_dir():
        raise DataFolderError(
            "weights", f'The folder of the music model, "{folder}", cannot be found. Connect that disk, or choose another folder in the settings.',
            path=folder,
        )


class InUse:
    """Held by the app and by every command from before it looks up the data folder; a move needs it alone."""

    def __init__(self, home: Path):
        self._file, self._slot = -1, 0
        try:
            home.mkdir(parents=True, exist_ok=True)
            self._file = os.open(home / LOCK, os.O_RDWR | os.O_CREAT, 0o600)
        except OSError:
            return  # What cannot be written cannot be moved either.
        if not self._share():
            self.close()
            raise DataFolderError("moving", "The data folder is being moved. Try again when that is finished.")

    def close(self) -> None:
        if self._file >= 0:
            os.close(self._file)
            self._file = -1

    @contextlib.contextmanager
    def alone(self) -> Iterator[None]:
        if self._file >= 0 and not self._claim():
            self._share()
            raise DataFolderError("busy", "Something else is using the data folder. Close Tape Deck and wait for other tape-deck commands, then try again.")
        try:
            yield
        finally:
            if self._file >= 0:
                self._share()

    if os.name == "nt":
        # Windows locks bytes and has no shared kind here: each user takes one of them, a move takes all.
        def _lock(self, start: int, count: int, free: bool = False) -> bool:
            import msvcrt

            os.lseek(self._file, start, os.SEEK_SET)
            try:
                msvcrt.locking(self._file, msvcrt.LK_UNLCK if free else msvcrt.LK_NBLCK, count)
                return True
            except OSError:
                return False

        def _share(self) -> bool:
            if self._slot < 0:
                self._lock(1, _SLOTS, free=True)
            self._slot = next((slot for slot in range(1, _SLOTS + 1) if self._lock(slot, 1)), 0)
            return self._slot > 0

        def _claim(self) -> bool:
            if self._slot > 0:
                self._lock(self._slot, 1, free=True)
            self._slot = -1 if self._lock(1, _SLOTS) else 0
            return self._slot < 0
    else:
        def _lock(self, kind: int) -> bool:
            import fcntl

            try:
                fcntl.flock(self._file, kind | fcntl.LOCK_NB)
                return True
            except OSError as exc:
                return exc.errno not in (errno.EWOULDBLOCK, errno.EAGAIN)  # Else this file system has no locks.

        def _share(self) -> bool:
            import fcntl

            return self._lock(fcntl.LOCK_SH)

        def _claim(self) -> bool:
            import fcntl

            return self._lock(fcntl.LOCK_EX)


def describe(home: Path) -> dict[str, Any]:
    folder = data_folder(home)
    return {"path": str(folder), "home": str(home), "free": shutil.disk_usage(folder).free}


def _holds_data(folder: Path) -> bool:
    return any((folder / name).is_file() for name in ("studio_settings.json", "tracks_index.json"))


def _is_link(path: Path) -> bool:
    return path.is_symlink() or home_move._is_junction(path)


def _walk(entry: Path) -> tuple[list[Path], list[Path], list[Path]]:
    """Folders, files and links below and including `entry`. Links are not followed."""
    if _is_link(entry):
        return [], [], [entry]
    if entry.is_file():
        return [], [entry], []
    folders, files, links = [entry], [], []
    for where, dirnames, filenames in os.walk(entry):
        for name in [*dirnames, *filenames]:
            path = Path(where) / name
            if _is_link(path):
                links.append(path)
                if name in dirnames:
                    dirnames.remove(name)
            elif name in dirnames:
                folders.append(path)
            elif path.is_file():  # Not a socket or a pipe.
                files.append(path)
    return folders, files, links


def _link(link: Path, copy: Path, old: Path) -> None:
    goal = home_move._plain_path(os.readlink(link))
    if link.parent == old:
        goal = os.path.join(old, goal)  # Such as models -> ../shared
    if home_move._is_junction(link):
        import _winapi

        _winapi.CreateJunction(goal, str(copy))
    else:
        os.symlink(goal, copy, target_is_directory=link.is_dir())


def _remove(path: Path) -> None:
    if home_move._is_junction(path):
        os.rmdir(path)
    elif path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)


def _mark(folder: Path, names: list[str]) -> None:
    home_move._write_json_atomic(folder / MARKER, {"entries": names})


def _clean(folder: Path) -> None:
    """Remove what MARKER names. It stays when something is in use, so that the next move tries again."""
    try:
        names = json.loads((folder / MARKER).read_text(encoding="utf-8"))["entries"]
    except FileNotFoundError:
        return
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise DataFolderError("unreadable", f"Could not read {folder / MARKER}: {exc}", file=folder / MARKER) from exc
    problem = None
    for name in names:
        if name in (*_DATA, *_COPIED_ONLY, _CACHE):
            try:
                _remove(folder / name)
            except OSError as exc:
                problem = exc
    if problem:
        raise DataFolderError("leftover", f"Could not delete what an earlier move left in {folder}: {problem}", path=folder) from problem
    (folder / MARKER).unlink(missing_ok=True)


def copy_file(source: Path, target: Path, advance: Callable[[int], None]) -> bytes:
    """Returns the SHA-256 of what was read. `advance` may raise to stop."""
    digest = hashlib.sha256()
    with source.open("rb") as reader, target.open("xb") as writer:
        while block := reader.read(_BLOCK):
            writer.write(block)
            digest.update(block)
            advance(len(block))
    shutil.copystat(source, target)
    return digest.digest()


def digest_on_disk(path: Path, advance: Callable[[int], None]) -> bytes:
    digest = hashlib.sha256()
    with path.open("rb") as reader:
        if hasattr(os, "posix_fadvise"):
            os.posix_fadvise(reader.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)  # Or memory would answer for the disk.
        while block := reader.read(_BLOCK):
            digest.update(block)
            advance(len(block))
    return digest.digest()


def _flush(files: list[Path]) -> None:
    """Returns when everything is on the disk, folders too. One call for all: a runtime has tens of thousands of files."""
    if hasattr(os, "sync"):
        os.sync()
        return
    for path in files:
        with contextlib.suppress(PermissionError), path.open("r+b") as stream:  # Read-only files refuse it.
            os.fsync(stream.fileno())


def _library(old: Path, pairs: list[tuple[str, str]]) -> dict[str, Any]:
    """The files that make the library, with the new paths. A library that kept the old ones would come up empty."""
    found = {}
    for name in home_move._JSON_TOP_LEVEL:
        try:
            found[name] = home_move._rewrite_value(json.loads((old / name).read_text(encoding="utf-8")), pairs)
        except FileNotFoundError:
            continue
        except (OSError, ValueError) as exc:
            raise DataFolderError("unreadable", f"Could not read {old / name}, so nothing was moved: {exc}", file=old / name) from exc
    return found


def move(
    home: Path,
    target: Path,
    *,
    use: InUse | None = None,
    progress: Progress | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> Path:
    """Copy everything to `target`, compare it, switch over, then delete it here. The engine must not run.

    A folder that already holds Tape Deck's data is used as it is, and this one is left alone. In a folder with other
    files a new one is made. Nothing changes here before the switch. Raises InterruptedError when cancelled.
    `use` is what the caller holds. `progress` gets "copy" or "verify", and bytes.
    """
    home, target = home.resolve(), target.expanduser().absolute()
    holder = use or InUse(home)
    try:
        with holder.alone():
            return _move(home, target, progress or (lambda *_step: None), cancelled or (lambda: False))
    finally:
        if use is None:
            holder.close()


def _move(home: Path, target: Path, progress: Progress, cancelled: Callable[[], bool]) -> Path:
    old = data_folder(home).resolve()
    (old / MARKER).unlink(missing_ok=True)  # It is in use, so whatever is there now is data.
    target = target.resolve() if target.is_dir() else target
    if target != old:
        _clean(target)
        if target != home and target.is_dir() and not _holds_data(target) and any(target.iterdir()):
            target = target / FOLDER_NAME
            if target != old:
                _clean(target)
    if target == old:
        return old
    if _holds_data(target):
        _choose(home, target)
        return target
    if target != home and target.is_dir() and any(target.iterdir()):
        raise DataFolderError("notEmpty", f"The folder is not empty: {target}", path=target)
    if target != home and target.is_relative_to(old):
        raise DataFolderError("inside", "Choose a folder outside the current one")

    entries = [old / name for name in _DATA if os.path.lexists(old / name)]
    # On the way back to a checkout its own files are there already, and stay.
    entries += [old / name for name in _COPIED_ONLY if os.path.lexists(old / name) and not os.path.lexists(target / name)]
    if taken := next((target / entry.name for entry in entries if os.path.lexists(target / entry.name)), None):
        raise DataFolderError("notEmpty", f"The folder is not empty: {taken}", path=taken)
    pairs = [(form, str(target)) for form in dict.fromkeys((os.path.abspath(old), os.path.realpath(old)))]
    library = _library(old, pairs)

    names, made_target = [entry.name for entry in entries], not target.exists()
    try:
        target.mkdir(parents=True, exist_ok=True)
        _mark(target, names)
        _copy(old, target, entries, progress, cancelled)
        for name, content in library.items():
            home_move._write_json_atomic(target / name, content)
        home_move._rewrite_json_files(target, pairs)
        if home_move._rewrite_runtime(target / ".runtime", pairs):
            home_move._check_runtime(target / ".runtime")
        (target / MARKER).unlink()
        _flush([*home_move._json_candidates(target), *target.glob(".runtime/*/venv/pyvenv.cfg")])
        _choose(home, target)
    except BaseException as exc:
        with contextlib.suppress(OSError, DataFolderError):
            if target.is_dir():
                _mark(target, names)
                _clean(target)
            if made_target:
                target.rmdir()
        if isinstance(exc, OSError) and not isinstance(exc, InterruptedError):
            raise DataFolderError("failed", f"Could not move to {target}, so nothing was changed: {exc}", path=target, reason=exc) from exc
        raise
    _flush([home / CHOICE])
    try:
        _mark(old, [*(name for name in names if name not in _COPIED_ONLY), _CACHE])
        _clean(old)
        if old != home:
            for name in _COPIED_ONLY:
                with contextlib.suppress(OSError):
                    (old / name).rmdir()  # Only when empty: it may hold what the home folder lacks.
    except (OSError, DataFolderError) as exc:
        home_move._warn(f"The data folder is now {target}, but something in the old one is in use and stays there: {exc}")
    return target


def _copy(old: Path, target: Path, entries: list[Path], progress: Progress, cancelled: Callable[[], bool]) -> None:
    folders, files, links = [], [], []
    for entry in entries:
        for found, more in zip((folders, files, links), _walk(entry)):
            found += more
    # uv links the files of the runtime to its cache; copied one by one they would need twice the space.
    sizes = {(info.st_dev, info.st_ino) if info.st_ino else path: info.st_size for path in files for info in [path.stat()]}
    total, done = sum(sizes.values()), 0
    free = shutil.disk_usage(target).free
    if total > free:
        need, have = f"{total / 1e9:.1f}", f"{free / 1e9:.1f}"
        raise DataFolderError("space", f"Not enough space in {target}: {need} GB needed, {have} GB free", path=target, need=need, free=have)

    def step(stage: str) -> Callable[[int], None]:
        def advance(count: int) -> None:
            nonlocal done
            if cancelled():
                raise InterruptedError("Cancelled")
            done += count
            progress(stage, done, total)

        advance(0)
        return advance

    advance = step("copy")
    for folder in folders:
        (target / folder.relative_to(old)).mkdir(parents=True, exist_ok=True)
    for link in links:  # Before the files, because some disks cannot hold them.
        try:
            _link(link, target / link.relative_to(old), old)
        except OSError as exc:
            raise DataFolderError(
                "links", f"The disk of {target} cannot hold the links that the engine's runtime needs, as with exFAT and FAT32. Choose one with another file system. ({exc})",
                path=target,
            ) from exc
    first: dict[tuple[int, int], Path] = {}
    copies: list[tuple[Path, bytes]] = []
    for path in files:
        copy, info = target / path.relative_to(old), path.stat()
        key = (info.st_dev, info.st_ino)
        if info.st_ino and key in first:
            try:
                os.link(first[key], copy)
                continue
            except OSError:
                total += info.st_size
        copies.append((copy, copy_file(path, copy, advance)))
        first.setdefault(key, copy)
    _flush([copy for copy, _ in copies])
    done = 0
    advance = step("verify")
    for copy, digest in copies:
        if digest_on_disk(copy, advance) != digest:
            raise DataFolderError("damaged", f"The copy at {copy} differs from the original. Check that disk.", path=copy)


def _choose(home: Path, folder: Path) -> None:
    if folder == home:
        (home / CHOICE).unlink(missing_ok=True)
    else:
        home_move._write_json_atomic(home / CHOICE, {"path": str(folder)})
