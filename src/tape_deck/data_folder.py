"""Where songs, results, settings, the engine runtime and downloaded weights are: the home folder, or one the user chose.

The home folder keeps only a note that names the other one. ``desktop/data-folder.cjs`` reads the same note.

A move copies everything into INCOMING in the target and compares it, renames the originals into ASIDE, and then writes
the note, which is the only switch: until then nothing in the target looks like a library. After it the copies get their
real names, and when those are on the disk and complete, ASIDE becomes OLD, which is deleted. Originals that changed during
the copy stop the move before that. For a move that was killed the next start puts the originals back,
or goes on when the note was written (`_settle`). Nothing outside these three folders is ever deleted.
"""

from __future__ import annotations

import contextlib
import errno
import hashlib
import json
import os
import random
import re
import shutil
import stat
import time
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator

from . import home_move

CHOICE = "data-folder.json"
LOCK = "data-folder.lock"
INCOMING, ASIDE, OLD = "tape-deck-incoming", "tape-deck-being-moved", "tape-deck-old-data"
_JOURNAL = "move.json"  # In each of them: whose move it is, and where to.
FOLDER_NAME = "tape-deck"
# Named one by one because the home folder of a checkout is the checkout.
_DATA = (
    "bin", ".config", ".runtime", "models", "outputs", "review", "music-library",
    "studio_settings.json", "tracks_index.json", "custom_presets.json",
)
_SETTINGS = "studio_settings.json"
_LONE = {_SETTINGS}  # The app writes it at once, also into an empty folder.
_COPIED_ONLY = ("configs",)  # Tracked in a checkout.
_CACHE = ".cache"  # Made again when needed.
_BLOCK = 4 * 1024 * 1024
_SLOTS = 1000
_PATIENCE = 2.0  # Seconds for another start to finish.

Progress = Callable[[str, int, int], None]


class DataFolderError(home_move.HomeMoveError):
    """`key` names the text of the app for it (data.error.*), with `values` to fill in."""

    def __init__(self, key: str, text: str, **values: Any):
        super().__init__(text)
        self.ended = False  # Set by a worker that may not go on after it.
        self.key, self.values = f"data.error.{key}", {name: str(value) for name, value in values.items()}


def aside_name(path: Path) -> Path:
    """A free name beside `path`. The ending changes because the engine takes every model file that it finds in a folder."""
    number = 1
    while os.path.lexists(free := path.with_name(f"{path.name}.old{f'-{number}' if number > 1 else ''}")):
        number += 1
    return free


def set_aside(path: Path) -> Path:
    """Rename what has to make way, and return its new name: it may be the user's only copy."""
    free = aside_name(path)
    _rename(path, free)
    return free


def damaged_files(folder: Path) -> list[Path]:
    """Lists and settings that could not be read and got a name from `aside_name`."""
    known = re.compile(rf"({'|'.join(map(re.escape, home_move._JSON_TOP_LEVEL))})\.old(-\d+)?")
    return sorted(path for path in folder.iterdir() if known.fullmatch(path.name))


def put_in_place(working: Path, target: Path) -> None:
    """Give a finished file its name. Another one that had it stays beside it."""
    former = set_aside(target) if os.path.lexists(target) else None
    try:
        os.replace(working, target)
    except BaseException:
        if former:
            _rename(former, target)
        raise


def program_folder() -> Path | None:
    """The folder of the installed app, None in a checkout. It is only for the files of the program."""
    source = Path(__file__).resolve().parents[1]
    studio = source.parent
    return studio.parents[1] if (source.name, studio.name, studio.parent.name) == ("source", "studio", "resources") else None


def refuse_program_folder(folder: str | Path) -> None:
    """Called for a folder that the user chooses for data, models or bundles. One that is in use already goes on working."""
    program = program_folder()
    if program and _inside(Path(folder).expanduser().absolute(), [program]):
        raise DataFolderError(
            "program", f"{folder} is inside the program folder of Tape Deck, which is only for the program's own files. Choose a folder outside {program}.",
            path=folder, program=program,
        )


def _note(home: Path) -> dict[str, str]:
    """`path` is the data folder; `from` is the one before it, until that move is through."""
    try:
        note = json.loads((home / CHOICE).read_text(encoding="utf-8"))
        return {name: str(Path(note[name])) for name in ("path", "from") if name == "path" or name in note}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise DataFolderError("unreadable", f"Could not read {home / CHOICE}: {exc}", file=home / CHOICE) from exc


def data_folder(home: Path) -> Path:
    note = _note(home)
    if not note:
        return home
    chosen = Path(note["path"])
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
    """Held by the app and by every command from before it looks up the data folder; a move needs it alone.

    Taking it first settles a move that was killed.
    """

    def __init__(self, home: Path):
        self._file, self._slot = -1, 0
        try:
            home.mkdir(parents=True, exist_ok=True)
            self._file = os.open(home / LOCK, os.O_RDWR | os.O_CREAT, 0o600)
        except OSError:
            return  # What cannot be written cannot be moved either.
        until = time.monotonic() + _PATIENCE
        try:
            while True:
                if self._share():
                    needed = _unfinished(home)
                    if not needed:
                        return
                    if self._claim():
                        _settle(home)
                        self._share()
                        return
                    if needed == "deletion" and self._share():
                        return  # The other one uses the folder already; these can wait.
                if time.monotonic() > until:
                    raise DataFolderError("moving", "The data folder is being moved. Try again when that is finished.")
                self._release()
                time.sleep(random.uniform(0.02, 0.2))  # Two starts at once would keep each other from being alone.
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        if self._file >= 0:
            os.close(self._file)
            self._file = -1

    def others(self) -> bool:
        """Whether another command uses the folder now."""
        if self._file < 0:
            return False
        alone = self._claim()
        self._share()
        return not alone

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

        def _release(self) -> None:
            if self._slot:
                self._lock(max(self._slot, 1), _SLOTS if self._slot < 0 else 1, free=True)
            self._slot = 0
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

        def _release(self) -> None:
            import fcntl

            self._lock(fcntl.LOCK_UN)


def describe(home: Path) -> dict[str, Any]:
    """`left` is old data that could not be deleted, or with `needed` originals whose copy is not complete."""
    folder, old = data_folder(home), _note(home).get("from")
    left = next((name for name in (ASIDE, OLD) if old and (Path(old) / name).is_dir()), "")
    return {
        "path": str(folder), "home": str(home), "free": shutil.disk_usage(folder).free,
        "left": str(Path(old) / left) if left else "", "needed": left == ASIDE,
    }


def is_in(home: Path, folder: Path) -> bool:
    """Whether `folder` is still the data folder, with everything in its place."""
    try:
        return os.path.realpath(_note(home).get("path", home)) == os.path.realpath(folder) and not os.path.lexists(folder / ASIDE)
    except DataFolderError:
        return False


def _held(folder: Path) -> set[str]:
    """Which of _DATA it has, without folders that are empty: the app makes those anywhere."""
    def full(path: Path) -> bool:
        if _is_link(path) or path.is_file():
            return True
        return any(files or any(_is_link(Path(where) / name) for name in names) for where, names, files in os.walk(path))

    return {name for name in _DATA if full(folder / name)}


def _holds_data(folder: Path) -> bool:
    return any((folder / name).is_file() for name in (_SETTINGS, "tracks_index.json"))


def _is_link(path: Path) -> bool:
    return path.is_symlink() or home_move._is_junction(path)


def _walk(entry: Path) -> tuple[list[Path], list[Path], list[Path]]:
    """Folders, files and links below and including `entry`. Links are not followed."""
    if _is_link(entry):
        return [], [], [entry]
    if entry.is_file():
        return [], [entry], []

    def refuse(error: OSError) -> None:  # What is skipped would be missing from the copy.
        raise DataFolderError("unreadable", f"Could not read {error.filename}, so nothing was moved: {error}", file=error.filename) from error

    folders, files, links = [entry], [], []
    for where, dirnames, filenames in os.walk(entry, onerror=refuse):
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


def _identity(path: Path) -> tuple[int, int] | None:
    info = path.stat()
    return (info.st_dev, info.st_ino) if info.st_ino else None


def _inside(target: Path, folders: Iterable[Path]) -> bool:
    """Whether `target` is in one of them (all of them, with those below, must be given), whatever its path looks like:
    it may lead there through a link, a mount or another letter case."""
    known = {_identity(folder) for folder in folders} - {None}
    real = Path(os.path.realpath(target))
    return any(_identity(place) in known for place in (real, *real.parents) if place.exists())


def _open(folder: Path, home: Path, target: Path | None = None) -> None:
    """Make a folder of ours, whose note comes before anything else in it."""
    folder.mkdir()
    home_move._write_json_atomic(folder / _JOURNAL, {"home": str(home)} | ({"target": str(target)} if target else {}))


def _journal(folder: Path, home: Path) -> dict[str, str]:
    """Raises when the folder is not ours: nothing in it may be touched then."""
    if _is_link(folder) or not folder.is_dir():
        raise DataFolderError("unfinished", f"{folder} is in the way of a move. Move it away, then try again.", path=folder)
    try:
        journal = json.loads((folder / _JOURNAL).read_text(encoding="utf-8"))
        owner = Path(journal["home"])
    except FileNotFoundError:
        if all(path.name.startswith(_JOURNAL) for path in folder.iterdir()):
            return {}  # Killed before the first note, or after everything else was deleted.
        raise DataFolderError("unfinished", f"{folder} is not from a move of this Tape Deck. Move it away, then try again.", path=folder) from None
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise DataFolderError("unreadable", f"Could not read {folder / _JOURNAL}: {exc}", file=folder / _JOURNAL) from exc
    if owner != home and owner.is_dir():
        raise DataFolderError("unfinished", f"{folder} belongs to a move of {owner}. Start Tape Deck there first.", path=folder)
    return journal


def _drop(folder: Path, home: Path) -> None:
    """Delete a folder of ours, its note last, so that what is left stays recognisable. Needs no space."""
    if not os.path.lexists(folder):
        return
    _journal(folder, home)
    for path in folder.iterdir():
        if path.name.startswith(_JOURNAL):
            continue
        if path.is_dir() and not _is_link(path):
            shutil.rmtree(path)
        elif home_move._is_junction(path):
            os.rmdir(path)
        else:
            path.unlink()
    for path in folder.glob(f"{_JOURNAL}*"):
        path.unlink()
    os.rmdir(folder)


def _complete(incoming: Path, home: Path) -> bool:
    """Whether it has files of a copy that was finished: once its move switched, that may be the only one there is."""
    try:
        return bool(_pending(incoming, home) and _journal(incoming, home).get("complete"))
    except DataFolderError:
        return False  # Not ours, so neither used nor deleted.


def _drop_unneeded(folder: Path, live: Path, home: Path) -> None:
    """Delete the copy in `folder` of a move that was taken back: the originals are in `live` again."""
    incoming = folder / INCOMING
    if _complete(incoming, home):
        if _held(live) & _held(folder) - _held(incoming):
            return  # Some of it has its real name already, so it had switched. `_move` asks the user.
        _drop(folder / OLD, home)
        _rename(incoming, folder / OLD)  # In one step: half of it must not count as complete.
    for name in (INCOMING, OLD):
        _drop(folder / name, home)


def _rename(source: Path, target: Path) -> None:
    for wait in (0.1, 0.3, 1.0, 0.0):
        try:
            return os.rename(source, target)
        except PermissionError:
            if os.name != "nt" or not wait:
                raise
            time.sleep(wait)  # A virus scanner holds new files for a moment.


def _take(folder: Path, target: Path) -> None:
    """Rename what a folder of ours holds to its place in `target`. What is there already stays, and is an error."""
    for path in folder.iterdir():
        place = target / path.name
        if path.name.startswith(_JOURNAL):
            continue
        if place.is_dir() and not _is_link(place):
            for where, _folders, _files in os.walk(place, topdown=False):
                with contextlib.suppress(OSError):
                    os.rmdir(where)  # Empty ones hold nothing.
        if os.path.lexists(place):
            raise DataFolderError(
                "inTheWay", f"A move was interrupted, and {path} cannot be put into place because {place} already exists. Move that away and start again.",
                original=path, path=place,
            )
        _rename(path, place)


def _pending(folder: Path, home: Path) -> bool:
    """Whether a folder of ours holds data."""
    return os.path.lexists(folder) and bool(_journal(folder, home)) and any(not path.name.startswith(_JOURNAL) for path in folder.iterdir())


def _is_gone(live: Path, old: Path) -> bool:
    """Whether the copy is, such as with another disk in the same place. The originals are not."""
    held = _held(live)
    return held <= _LONE and bool(_held(old / ASIDE) - held)


def _unfinished(home: Path) -> str:
    """"move" for one to be settled before anything reads the folder, "deletion" when only that is left."""
    note = _note(home)
    live, old = Path(note.get("path", home)), Path(note["from"]) if "from" in note else None
    try:
        if os.path.lexists(live / ASIDE) or _complete(live / INCOMING, home.resolve()) or old and live.is_dir() and _is_gone(live, old):
            return "move"
    except OSError:
        return "move"  # `_settle` says what is wrong.
    return "deletion" if old or any(os.path.lexists(folder / name) for folder in {live, home} for name in (INCOMING, OLD)) else ""


def _settle(home: Path) -> None:
    """End a move that stopped after its switch, take back one that stopped before it, and delete what is not needed.
    Nothing else may be using the folder."""
    home = home.resolve()
    note = _note(home)
    live, old = Path(note.get("path", home)), Path(note["from"]) if "from" in note else None
    if not live.is_dir():
        return  # `data_folder` tells the user.
    place = live / INCOMING
    try:
        if old and not _complete(place, home) and _is_gone(live, old) and _pending(old / ASIDE, home):
            _choose(home, old)
            live, old = old, None
            place = live / INCOMING
        if complete := _complete(place, home):  # Without `old` the note was deleted, or this disk lost the new names.
            _take(place, live)
        if complete or old and _pending(old / ASIDE, home):  # Killed after the last one, their names may not be written yet.
            _flush([home / CHOICE] if (home / CHOICE).exists() else [])
            _sync_folders([*([place] if place.is_dir() else []), live, home])
        if complete:
            _drop(place, home)
        place = live / ASIDE
        if os.path.lexists(place):
            target = _journal(place, home).get("target")
            if _held(live) and _held(live) <= _LONE and _held(place) - _LONE:
                # Written by a start that did not know of the originals.
                _rename(live / _SETTINGS, live / f"{Path(_SETTINGS).stem}.{time.time_ns()}.json")
            _take(place, live)
            if target and Path(target).is_dir():  # Or its disk is gone; the next move there does this.
                with contextlib.suppress(OSError, DataFolderError):
                    _drop_unneeded(Path(target), live, home)
            _drop(place, home)
    except OSError as exc:
        raise DataFolderError("back", f"A move was interrupted, and the files in {place} cannot be put into place: {exc}. Start again to retry.", path=place, reason=exc) from exc
    try:
        if old and old.is_dir():
            if _pending(old / ASIDE, home):
                # No sync tells of a disk that is gone, and then the originals are all there is.
                if not live.is_dir() or (lost := _held(old / ASIDE) - _held(live)):
                    home_move._warn(f"{old / ASIDE} is kept, because {live} is not there or lacks {', '.join(sorted(lost)) if live.is_dir() else 'everything'}.")
                    return
                _drop(old / OLD, home)
                _rename(old / ASIDE, old / OLD)
            _drop(old / ASIDE, home)
            _drop(old / OLD, home)
            if old != home:
                for name in _COPIED_ONLY:
                    with contextlib.suppress(OSError):
                        os.rmdir(old / name)  # Only when empty: it may hold what the home folder lacks.
            _choose(home, live)
        for folder in {live, home}:
            if not _complete(folder / INCOMING, home):
                _drop(folder / INCOMING, home)
            _drop(folder / OLD, home)
    except (OSError, DataFolderError) as exc:
        home_move._warn(f"Everything is in {live}, but something that is no longer needed could not be deleted: {exc}. Close the programs that use it; the next start tries again.")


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


def _sync_folders(folders: Iterable[Path]) -> None:
    """After `_flush`, which reports no errors: this does."""
    if os.name == "nt":
        return  # Has no such call; NTFS keeps a log of its names.
    for folder in folders:
        number = os.open(folder, os.O_RDONLY)
        try:
            os.fsync(number)
        except OSError as exc:
            if exc.errno not in (errno.EINVAL, errno.ENOTSUP):  # Some file systems cannot.
                raise
        finally:
            os.close(number)


def _library(old: Path, pairs: list[tuple[str, str]]) -> dict[str, Any]:
    """The files that make the library, with the new paths. A library that kept the old ones would come up empty."""
    found = {}
    for name in home_move._JSON_TOP_LEVEL:
        try:
            found[name] = home_move._rewrite_value(json.loads((old / name).read_text(encoding="utf-8-sig")), pairs)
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
    """Move everything to `target`. The engine must not run.

    A folder that already holds Tape Deck's data is used as it is, and this one is left alone. In a folder with other
    files a new one is made. Raises InterruptedError when cancelled. `use` is what the caller holds. `progress` gets
    "copy" or "verify", and bytes.
    """
    holder = use or InUse(home)
    try:
        with holder.alone():
            return _move(home, target.expanduser().absolute(), progress or (lambda *_step: None), cancelled or (lambda: False))
    finally:
        if use is None:
            holder.close()


def _same(one: Path, other: Path) -> bool:
    return one == other or one.exists() and other.exists() and os.path.samefile(one, other)


def _move(given: Path, target: Path, progress: Progress, cancelled: Callable[[], bool]) -> Path:
    _settle(given)
    home, stored = given.resolve(), data_folder(given)
    old = stored.resolve()

    def tidy(folder: Path) -> Path:
        folder = next((known for known in (home, old) if _same(known, folder)), folder)
        if folder != old and folder.is_dir():
            if _pending(folder / ASIDE, home):
                # Whether the move that made it got through is not known any more.
                raise DataFolderError("unfinished", f"{folder / ASIDE} has files of an unfinished move, maybe your only songs and settings. To use them, move what is in it to {folder} and choose that folder again. If you do not need them, move it away, then try again.", path=folder / ASIDE)
            if _complete(folder / INCOMING, home):
                raise DataFolderError(
                    "copy", f"{folder / INCOMING} holds a complete copy of a move that was interrupted, maybe the only one. "
                    f"To use it, move what is in it to {folder} and choose that folder again. If Tape Deck already shows all your songs, delete {folder / INCOMING} instead.", path=folder / INCOMING, folder=folder,
                )
            try:
                for name in (INCOMING, ASIDE, OLD):
                    _drop(folder / name, home)
            except OSError as exc:
                raise DataFolderError("leftover", f"Could not delete what an earlier move left in {folder}: {exc}", path=folder) from exc
        return folder

    target = tidy(target.resolve() if target.is_dir() else target)
    if target not in (home, old) and target.is_dir() and not _holds_data(target) and any(target.iterdir()):
        target = tidy(target / FOLDER_NAME)
    if target == old:
        return old
    refuse_program_folder(target)

    names = [*_DATA, *(path.name for path in damaged_files(old))]
    entries = [old / name for name in names if os.path.lexists(old / name)]
    going = [entry for entry in (*entries, old / _CACHE, old / OLD) if os.path.lexists(entry)]
    folders = [folder for entry in going for folder in _walk(entry)[0]]
    inside = DataFolderError("inside", "Choose a folder outside the current one")
    if _inside(target, folders if target == home else [old, *folders]):
        raise inside
    if _holds_data(target):
        _choose(home, target)
        return target
    if target != home and target.is_dir() and any(target.iterdir()):
        raise DataFolderError("notEmpty", f"The folder is not empty: {target}", path=target)

    # On the way back to a checkout its own files are there already, and stay.
    entries += [old / name for name in _COPIED_ONLY if os.path.lexists(old / name) and not os.path.lexists(target / name)]
    if taken := next((target / entry.name for entry in entries if os.path.lexists(target / entry.name)), None):
        raise DataFolderError("notEmpty", f"The folder is not empty: {taken}", path=taken)
    # Paths may be stored as the folder was named or as what that name led to.
    pairs = [(form, str(target)) for form in dict.fromkeys((os.path.abspath(stored), os.path.abspath(old), os.path.realpath(old)))]
    library, before = _library(old, pairs), _states(old, entries)

    if not target.is_dir() and not target.parent.is_dir():  # Made, it could be below the place of a missing disk.
        raise DataFolderError("missing", f"{target.parent} does not exist. Connect that disk, or make the folder first.", path=target.parent)
    made, staging, aside = not target.exists(), target / INCOMING, old / ASIDE
    try:
        _open(aside, home, target)  # First, so that the next start knows of the other one.
        target.mkdir(exist_ok=True)
        _open(staging, home)
        # A mounted view of the inside may have an identity of its own, but then the new folder turns up in there too.
        if any(INCOMING in names for entry in going for _, names, _ in os.walk(entry)):
            raise inside
        _copy(old, staging, entries, progress, cancelled)
        for name, content in library.items():
            home_move._write_json_atomic(staging / name, content)
        home_move._rewrite_json_files(staging, pairs, strict=True)
        kept_lists = [staging / path.name for path in damaged_files(old) if path.name.startswith("tracks_index.json.")]
        for kept in kept_lists:
            _rewrite_kept(kept, pairs)
        moved_runtime = home_move._rewrite_runtime(staging / ".runtime", pairs)
        rewritten = (*home_move._json_candidates(staging), *kept_lists, *staging.glob(".runtime/*/venv/pyvenv.cfg"))
        _flush([path for path in rewritten if path.is_file()])  # Not everyone has every one of them.

        files = _states(staging, entries)
        for name in dict.fromkeys((*names, _CACHE, *(entry.name for entry in entries if old != home))):
            if os.path.lexists(old / name):
                _rename(old / name, aside / name)
        _arrived(staging, files, aside)
        # From here on it may become the only copy. The note about it is not written again.
        home_move._write_json_atomic(staging / _JOURNAL, {"home": str(home), "complete": True})
        _flush([])
        _sync_folders([*(folder for entry in entries for folder in _walk(staging / entry.name)[0]), staging, target, aside, old])
        with contextlib.suppress(PermissionError):  # It may be one that can be entered but not listed.
            _sync_folders([target.parent])
        _unchanged(aside, before)
        _choose(home, target, old)
    except BaseException as exc:
        if _note(home) != {"path": str(target), "from": str(old)}:
            _take_back(old, home, target, made, exc)
            if isinstance(exc, OSError) and not isinstance(exc, InterruptedError):
                raise DataFolderError("failed", f"Could not move to {target}, so nothing was changed: {exc}", path=target, reason=exc) from exc
            raise
    _settle(home)
    if moved_runtime:
        home_move._check_runtime(target / ".runtime")
    return target


def _rewrite_kept(path: Path, pairs: list[tuple[str, str]]) -> None:
    """The new paths in a song list that only had damaged entries. One that is no JSON stays as it is, byte for byte."""
    if path.is_symlink():
        return
    info = path.stat()
    try:
        data = json.loads(path.read_bytes().decode("utf-8-sig"))
        if (updated := home_move._rewrite_value(data, pairs)) != data:
            home_move._write_json_atomic(path, updated)
            os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns))  # By which the app knows that the user has seen it.
    except (ValueError, RecursionError):
        pass


def _take_back(old: Path, home: Path, target: Path, made: bool, cause: BaseException) -> None:
    try:
        _settle(home)
    except DataFolderError as exc:
        raise exc from cause
    if made:
        with contextlib.suppress(OSError):
            os.rmdir(target)


def _state(path: Path) -> tuple[int, int, int]:
    info = os.lstat(path)
    return stat.S_IFMT(info.st_mode), info.st_size, info.st_mtime_ns


def _states(staging: Path, entries: list[Path]) -> dict[Path, tuple[int, int, int]]:
    """Of all files and links, by their path in `staging`."""
    return {
        path.relative_to(staging): _state(path)
        for entry in entries for kind in _walk(staging / entry.name)[1:] for path in kind
    }


def _arrived(staging: Path, files: dict[Path, tuple[int, int, int]], aside: Path) -> None:
    """Every copy must still be there now that the originals have other names, and not be one of them."""
    for name, state in files.items():
        path, original = staging / name, aside / name
        if not os.path.lexists(path) or _state(path) != state:
            raise DataFolderError("damaged", f"The copy at {path} is gone or has changed. Check that disk.", path=path)
        if os.path.lexists(original) and os.path.samestat(os.lstat(path), os.lstat(original)):
            raise DataFolderError("inside", "Choose a folder outside the current one")


def _unchanged(aside: Path, before: dict[Path, tuple[int, int, int]]) -> None:
    """The originals are deleted after the switch, so they may hold nothing that came or changed while they were copied."""
    entries = [path for path in aside.iterdir() if path.name != _CACHE and not path.name.startswith(_JOURNAL)]
    for name, state in _states(aside, entries).items():
        if before.get(name) != state:
            raise DataFolderError("changed", f"{name} was added or changed during the move, so nothing was moved. Close what writes there, then try again.", path=name)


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
        (target / folder.relative_to(old)).mkdir()  # Without parents: `target` is gone when its disk is.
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


def _choose(home: Path, folder: Path, old: Path | None = None) -> None:
    if folder == home and old is None:
        (home / CHOICE).unlink(missing_ok=True)
    else:
        home_move._write_json_atomic(home / CHOICE, {"path": str(folder)} | ({"from": str(old)} if old else {}))
    _sync_folders([home])
