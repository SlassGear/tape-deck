"""One-time move of the data folder Tape Deck used under its old name.

Tape Deck 0.1.0 shipped as "ACE Music Studio" and kept its data in ``~/.ace-music-studio``.
The first start of a newer version renames that folder to ``~/.tape-deck`` and rewrites the
absolute paths stored inside it; nothing reads the old folder afterwards. When both folders
exist, both are left alone and ``~/.tape-deck`` is used. The desktop app does the same rename
in ``desktop/main.cjs`` and leaves the path rewrite to the worker (:func:`finish_move`).
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

OLD_HOME_NAME = ".ace-music-studio"
HOME_NAME = ".tape-deck"
# Written into the old folder before the rename so it travels with the data. It lists the old
# absolute forms of the folder whose occurrences inside the moved data still need rewriting;
# it is removed once the rewrite is done, so a rewrite cut short is finished at the next start.
MOVE_MARKER = ".moved-from.json"
LOCK_FILE = ".moved-from.lock"

# Absolute paths are stored by the app (settings, track index, output sidecars) and by the
# acemusic engine (.config/acemusic/settings.json keeps the models folder).
_JSON_TOP_LEVEL = ("studio_settings.json", "tracks_index.json", "custom_presets.json")
_JSON_TREES = (".config", "outputs")
_MAX_JSON_BYTES = 16 * 1024 * 1024
# The engine's Python runtime is a venv whose pyvenv.cfg, launcher scripts and symlinks name
# the folder it was created in; the package trees below never do.
_RUNTIME_SKIP_DIRS = frozenset({"site-packages", "__pycache__", "include", "share", "lib", "Lib", "lib64"})
_MAX_TEXT_BYTES = 1024 * 1024
# Written into .runtime when a moved engine runtime no longer starts (see _check_runtime); the
# runtime then counts as missing until a deploy replaces the broken environment.
RUNTIME_BROKEN_FLAG = ".tape-deck-needs-redeploy"
_TMP_SUFFIX = ".tape-deck-move.tmp"
# Windows refuses to rename a folder while anything holds a file in it open (a racing start
# writing its marker, a virus scanner), so a failed rename is retried for a moment.
_RENAME_ATTEMPTS = 10
_RENAME_RETRY_DELAY = 0.2

class HomeMoveError(RuntimeError):
    """The old folder could not be moved; nothing should start until it is."""


MOVED = "moved"
KEPT_BOTH = "kept-both"
FAILED = "failed"
NOTHING = "none"


def move_old_home(user_home: Path) -> tuple[str, str]:
    """Rename ``user_home/.ace-music-studio`` to ``user_home/.tape-deck`` once.

    Returns ``(status, detail)``. Nothing is deleted except an empty ``.tape-deck`` folder that
    an earlier start created; when the rename fails, the old folder is left as it was.
    """
    old = user_home / OLD_HOME_NAME
    new = user_home / HOME_NAME
    if not old.is_dir():
        return NOTHING, ""
    if os.path.lexists(new):
        if not _is_empty_dir(new):
            return (KEPT_BOTH if old.is_dir() else NOTHING), ""
        try:
            new.rmdir()
        except FileNotFoundError:
            pass
        except OSError as exc:
            return (FAILED, str(exc)) if old.is_dir() else (NOTHING, "")
    # Several starts can race here (two clicks, the CLI beside the app). The nonce lets each one
    # clean up only its own marker; whoever loses the rename finds the move already done.
    nonce = secrets.token_hex(8)
    marker = old / MOVE_MARKER
    for attempt in range(_RENAME_ATTEMPTS):
        try:
            payload = {"from": _path_forms(old), "nonce": nonce}
            _write_json_atomic(marker, payload)
            os.rename(old, new)
            _ensure_marker(new / MOVE_MARKER, payload)
            return MOVED, ""
        except OSError as exc:
            _drop_own_marker(marker, nonce)
            if not old.is_dir():
                return (NOTHING, "") if new.is_dir() else (FAILED, str(exc))
            error = exc
        if attempt + 1 < _RENAME_ATTEMPTS:
            time.sleep(_RENAME_RETRY_DELAY)
    return FAILED, str(error)


def finish_move(root: Path, user_home: Path) -> None:
    """Rewrite paths that still name the old folder inside a moved ``root``, then drop the marker.

    Only the default folder (``user_home/.tape-deck``) is touched; a folder chosen with
    TAPE_DECK_HOME or a developer checkout is used as it is. A folder the user renamed by hand
    (no marker) is recognised by settings that still name the old folder, and rewritten too.
    """
    if os.path.realpath(root) != os.path.realpath(user_home / HOME_NAME):
        return
    marker = root / MOVE_MARKER
    if marker.exists():
        _finish_locked(root, _finish_marked_move, root, marker)
        return
    forms = _manual_move_forms(root, user_home)
    if forms:
        _finish_locked(root, _rewrite_all, root, forms)
        return
    # Left behind when racing starts on Windows still had it open; nothing waits on it any more.
    if (root / LOCK_FILE).exists():
        try:
            (root / LOCK_FILE).unlink()
        except OSError:
            pass


def _finish_locked(root: Path, finish, *args) -> None:
    # Starts racing each other would otherwise swap the same files at once, which Windows refuses.
    lock = root / LOCK_FILE
    try:
        with _exclusive(lock):
            finish(*args)
    except OSError as exc:
        _warn(f"Could not finish updating paths in {root} after the move (retried at next start): {exc}")
        return
    try:
        lock.unlink()
    except OSError:
        pass  # another start still has it open; it is reused next time


def _finish_marked_move(root: Path, marker: Path) -> None:
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return  # another start finished it while this one waited
    except ValueError as exc:
        _warn(f"Could not read {marker}: {exc}")
        return
    olds = data.get("from") if isinstance(data, dict) else None
    _rewrite_all(root, [old for old in (olds if isinstance(olds, list) else []) if isinstance(old, str) and old])
    # A start that lost the race may have left its marker draft here when the folder moved.
    for stray in root.glob(f"{MOVE_MARKER}.*{_TMP_SUFFIX}"):
        stray.unlink(missing_ok=True)
    marker.unlink(missing_ok=True)


def _manual_move_forms(root: Path, user_home: Path) -> list[str]:
    """The old folder's paths if ``root`` is that folder renamed by hand, else nothing."""
    forms = list(dict.fromkeys([
        os.path.abspath(user_home / OLD_HOME_NAME),
        os.path.join(os.path.realpath(user_home), OLD_HOME_NAME),
    ]))
    # While the old folder exists its paths still work (both folders kept); leave them alone.
    if any(os.path.lexists(form) for form in forms):
        return []
    # Checked with the same rules the rewrite applies, so that whatever triggers it is gone
    # afterwards and later starts do nothing.
    pairs = _pairs(forms)
    if any(_json_needs_rewrite(probe, pairs) for probe in (root / "studio_settings.json", root / ".config" / "acemusic" / "settings.json")):
        return forms
    for cfg in root.glob(".runtime/*/venv/pyvenv.cfg"):
        # The rewrite does not follow symlinked folders inside .runtime either.
        if not (cfg.parent.is_symlink() or cfg.parent.parent.is_symlink()) and _text_needs_rewrite(cfg, pairs):
            return forms
    return []


@contextlib.contextmanager
def _exclusive(path: Path):
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        if os.name == "nt":
            import msvcrt

            # Waits up to ten seconds, then raises OSError.
            msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def _pairs(forms: list[str]) -> list[tuple[str, str]]:
    return [(old, str(Path(old).with_name(HOME_NAME))) for old in forms]


def _rewrite_all(root: Path, forms: list[str]) -> None:
    pairs = _pairs(forms)
    _rewrite_json_files(root, pairs)
    if _rewrite_runtime(root / ".runtime", pairs):
        _check_runtime(root / ".runtime")


def broken_venvs(runtime: Path) -> list[Path]:
    """Return the engine venvs under ``runtime`` whose Python no longer starts."""
    broken = []
    for venv in sorted(runtime.glob("*/venv")):
        if not (venv / "pyvenv.cfg").is_file():
            continue
        python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        if not os.path.lexists(python):
            continue  # never finished installing; deploy handles that already
        try:
            ok = subprocess.run(
                [str(python), "-I", "-c", "pass"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=60,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ).returncode == 0
        except (OSError, subprocess.SubprocessError):
            ok = False
        if not ok:
            broken.append(venv)
    return broken


def _check_runtime(runtime: Path) -> None:
    # The rewrite covers what uv writes on Linux, macOS and Windows; if the moved runtime still
    # does not start, say so instead of failing later inside the engine.
    if broken_venvs(runtime):
        (runtime / RUNTIME_BROKEN_FLAG).write_text("moved from ~/.ace-music-studio\n", encoding="utf-8")
        _warn(f"The engine runtime in {runtime} does not start after the move; deploy it again from Engine & Settings or with `tape-deck deploy`.")


def _json_needs_rewrite(path: Path, pairs: list[tuple[str, str]]) -> bool:
    data = _read_json(path)
    return data is not None and _rewrite_value(data, pairs) != data


def _text_needs_rewrite(path: Path, pairs: list[tuple[str, str]]) -> bool:
    try:
        return _rewritten_text(path, pairs) is not None
    except OSError:
        return False


def _ensure_marker(marker: Path, payload: dict[str, Any]) -> None:
    # A racing start overwrites the marker with its own, and removes it again when its rename
    # fails; if that lands between this start's write and rename, the folder moves without one.
    # The start whose rename succeeded puts it back.
    if marker.exists():
        return
    try:
        _write_json_atomic(marker, payload)
    except OSError as exc:
        _warn(f"Could not write {marker}: {exc}")


def _drop_own_marker(marker: Path, nonce: str) -> None:
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if isinstance(data, dict) and data.get("nonce") == nonce:
        try:
            marker.unlink(missing_ok=True)
        except OSError:
            # Windows: a racing start is reading it. Left there it does no harm: the next attempt
            # overwrites it, and it lists the same paths as any other start's marker.
            pass


def notice(status: str, user_home: Path, detail: str = "") -> str:
    """Return the message to show the user for a move result, or an empty string."""
    old = user_home / OLD_HOME_NAME
    new = user_home / HOME_NAME
    if status == KEPT_BOTH:
        return (
            f"Tape Deck uses {new}. The folder {old} from ACE Music Studio is no longer read; "
            f"move anything you still need from it into {new}, then delete it."
        )
    if status == FAILED:
        return (
            f"Could not move {old} to {new} ({detail}); nothing was changed. "
            "Another program is probably using that folder: close ACE Music Studio and any "
            "terminal or file manager open inside it, then start Tape Deck again to retry the move."
        )
    return ""


def _is_empty_dir(path: Path) -> bool:
    if path.is_symlink() or not path.is_dir():
        return False
    try:
        return not any(path.iterdir())
    except OSError:
        return False


def _path_forms(old: Path) -> list[str]:
    forms = [os.path.abspath(old)]
    if not old.is_symlink():
        # Stored paths were resolved, so a symlinked parent (e.g. /home -> /var/home) shows up too.
        real = os.path.realpath(old)
        if real not in forms:
            forms.append(real)
    return forms


def _replace_prefix(value: str, pairs: list[tuple[str, str]]) -> str:
    # normcase: Windows paths may be stored with another letter case than the marker recorded.
    folded = os.path.normcase(value)
    for old, new in pairs:
        old_folded = os.path.normcase(old)
        if folded == old_folded:
            return new
        for sep in {os.sep, "/"}:
            if folded.startswith(old_folded + os.path.normcase(sep)):
                return new + value[len(old):]
    return value


def _rewrite_value(value: Any, pairs: list[tuple[str, str]]) -> Any:
    if isinstance(value, str):
        return _replace_prefix(value, pairs)
    if isinstance(value, list):
        return [_rewrite_value(v, pairs) for v in value]
    if isinstance(value, dict):
        return {k: _rewrite_value(v, pairs) for k, v in value.items()}
    return value


def _json_candidates(root: Path) -> list[Path]:
    found = [root / name for name in _JSON_TOP_LEVEL]
    for tree in _JSON_TREES:
        for dirpath, _dirnames, filenames in os.walk(root / tree):
            found.extend(Path(dirpath) / f for f in filenames if f.endswith(".json"))
    return found


def _read_json(path: Path, *, strict: bool = False) -> Any:
    """The JSON value stored in ``path``, or None when it is missing, too big or not JSON.

    ``strict`` raises when it cannot be read."""
    try:
        if path.is_symlink() or not path.is_file():
            return None
        # A library of many songs is large, and would come up empty with the old paths.
        if path.stat().st_size > _MAX_JSON_BYTES and path.name not in _JSON_TOP_LEVEL:
            return None
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        if strict and isinstance(exc, OSError):
            raise
        return None


def _rewrite_json_files(root: Path, pairs: list[tuple[str, str]], *, strict: bool = False) -> None:
    for path in _json_candidates(root):
        data = _read_json(path, strict=strict)
        if data is None:
            continue
        updated = _rewrite_value(data, pairs)
        if updated != data:
            _write_json_atomic(path, updated)


def _rewrite_runtime(runtime: Path, pairs: list[tuple[str, str]]) -> bool:
    """Rewrite the engine runtime; return whether anything in it named the old folder."""
    if not runtime.is_dir():
        return False
    changed = False
    for dirpath, dirnames, filenames in os.walk(runtime):
        here = Path(dirpath)
        # Another start finishing the same move may be swapping files here at the same time;
        # skip its drafts and whatever it has just replaced.
        filenames = [f for f in filenames if not f.endswith(_TMP_SUFFIX)]
        for name in dirnames + filenames:
            entry = here / name
            if not (entry.is_symlink() or _is_junction(entry)):
                continue
            try:
                target = _plain_path(os.readlink(entry))
            except FileNotFoundError:
                continue
            moved = _replace_prefix(target, pairs)
            if moved != target:
                _relink(entry, moved)
                changed = True
        dirnames[:] = [
            d for d in dirnames
            if d not in _RUNTIME_SKIP_DIRS and not (here / d).is_symlink() and not _is_junction(here / d)
        ]
        for name in filenames:
            entry = here / name
            if entry.is_symlink():
                continue
            if name == "pyvenv.cfg" or here.name in ("bin", "Scripts"):
                try:
                    changed = _rewrite_text(entry, pairs) or changed
                except FileNotFoundError:
                    continue
    return changed


def _is_junction(path: Path) -> bool:
    # uv links each Python minor version to its patch release with a junction on Windows, which
    # is_symlink() does not report.
    try:
        tag = getattr(os.lstat(path), "st_reparse_tag", 0)
    except OSError:
        return False
    return tag == getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", -1)


def _plain_path(target: str) -> str:
    if target.startswith("\\\\?\\") and not target.startswith("\\\\?\\UNC\\"):
        return target[4:]
    return target


def _rewritten_text(path: Path, pairs: list[tuple[str, str]]) -> bytes | None:
    """The new content of a runtime text file, or None when it needs no change."""
    if path.stat().st_size > _MAX_TEXT_BYTES:
        return None
    data = path.read_bytes()
    if b"\0" in data:
        return None
    updated = data
    flags = re.IGNORECASE if os.name == "nt" else 0
    for old, new in pairs:
        replacement = new.encode("utf-8")
        updated = re.sub(re.escape(old.encode("utf-8")) + rb"(?![\w.-])", lambda _m: replacement, updated, flags=flags)
    return None if updated == data else updated


def _rewrite_text(path: Path, pairs: list[tuple[str, str]]) -> bool:
    updated = _rewritten_text(path, pairs)
    if updated is None:
        return False
    _replace_file(path, lambda tmp: tmp.write_bytes(updated))
    return True


def _relink(link: Path, target: str) -> None:
    tmp = _tmp_path(link)
    if _is_junction(link):
        import _winapi  # Windows only, like junctions

        _winapi.CreateJunction(target, str(tmp))
        # A junction cannot be replaced in place; the gap is fine because only one start moves.
        os.rmdir(link)
        os.rename(tmp, link)
        return
    os.symlink(target, tmp, target_is_directory=os.path.isdir(link))
    try:
        os.replace(tmp, link)
    except OSError:
        tmp.unlink(missing_ok=True)
        raise


def _tmp_path(path: Path) -> Path:
    # Unique per call so that concurrent starts never write to or clean up each other's files.
    return path.with_name(f"{path.name}.{os.getpid()}-{secrets.token_hex(4)}{_TMP_SUFFIX}")


def _replace_file(path: Path, write) -> None:
    tmp = _tmp_path(path)
    try:
        write(tmp)
        if path.exists():
            shutil.copymode(path, tmp)
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def _write_json_atomic(path: Path, payload: Any) -> None:
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"

    def write(tmp: Path) -> None:
        with tmp.open("w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())  # Or a power cut could leave an empty file under the name.

    _replace_file(path, write)


def _warn(message: str) -> None:
    print(f"[tape-deck] {message}", file=sys.stderr, flush=True)
