"""One-time move of the data folder Tape Deck used under its old name.

Tape Deck 0.1.0 shipped as "ACE Music Studio" and kept its data in ``~/.ace-music-studio``.
The first start of a newer version renames that folder to ``~/.tape-deck`` and rewrites the
absolute paths stored inside it; nothing reads the old folder afterwards. When both folders
exist, both are left alone and ``~/.tape-deck`` is used. The desktop app does the same rename
in ``desktop/main.cjs`` and leaves the path rewrite to the worker (:func:`finish_move`).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any

OLD_HOME_NAME = ".ace-music-studio"
HOME_NAME = ".tape-deck"
# Written into the old folder before the rename so it travels with the data. It lists the old
# absolute forms of the folder whose occurrences inside the moved data still need rewriting;
# it is removed once the rewrite is done, so a rewrite cut short is finished at the next start.
MOVE_MARKER = ".moved-from.json"

# Absolute paths are stored by the app (settings, track index, output sidecars) and by the
# acemusic engine (.config/acemusic/settings.json keeps the models folder).
_JSON_TOP_LEVEL = ("studio_settings.json", "tracks_index.json", "custom_presets.json")
_JSON_TREES = (".config", "outputs")
_MAX_JSON_BYTES = 16 * 1024 * 1024
# The engine's Python runtime is a venv whose pyvenv.cfg, launcher scripts and symlinks name
# the folder it was created in; the package trees below never do.
_RUNTIME_SKIP_DIRS = frozenset({"site-packages", "__pycache__", "include", "share", "lib", "Lib", "lib64"})
_MAX_TEXT_BYTES = 1024 * 1024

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
            return KEPT_BOTH, ""
        try:
            new.rmdir()
        except OSError:
            return KEPT_BOTH, ""
    marker = old / MOVE_MARKER
    try:
        _write_json_atomic(marker, {"from": _path_forms(old)})
        os.rename(old, new)
    except OSError as exc:
        for leftover in (marker, _tmp_path(marker)):
            try:
                leftover.unlink()
            except OSError:
                pass
        return FAILED, str(exc)
    return MOVED, ""


def finish_move(root: Path) -> None:
    """Rewrite paths that still name the old folder inside a moved ``root``, then drop the marker."""
    marker = root / MOVE_MARKER
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return
    except (OSError, ValueError) as exc:
        _warn(f"Could not read {marker}: {exc}")
        return
    olds = data.get("from") if isinstance(data, dict) else None
    pairs = [
        (old, str(Path(old).with_name(HOME_NAME)))
        for old in (olds if isinstance(olds, list) else [])
        if isinstance(old, str) and old
    ]
    try:
        _rewrite_json_files(root, pairs)
        _rewrite_runtime(root / ".runtime", pairs)
        marker.unlink()
    except OSError as exc:
        _warn(f"Could not finish updating paths in {root} after the move (retried at next start): {exc}")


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
            "Close ACE Music Studio and anything else using that folder, then try again, "
            "or move the folder yourself."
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


def _rewrite_json_files(root: Path, pairs: list[tuple[str, str]]) -> None:
    for path in _json_candidates(root):
        if path.is_symlink() or not path.is_file() or path.stat().st_size > _MAX_JSON_BYTES:
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, ValueError):
            continue
        updated = _rewrite_value(data, pairs)
        if updated != data:
            _write_json_atomic(path, updated)


def _rewrite_runtime(runtime: Path, pairs: list[tuple[str, str]]) -> None:
    if not runtime.is_dir():
        return
    for dirpath, dirnames, filenames in os.walk(runtime):
        here = Path(dirpath)
        for name in dirnames + filenames:
            entry = here / name
            if entry.is_symlink():
                target = os.readlink(entry)
                moved = _replace_prefix(target, pairs)
                if moved != target:
                    _relink(entry, moved)
        dirnames[:] = [d for d in dirnames if d not in _RUNTIME_SKIP_DIRS and not (here / d).is_symlink()]
        for name in filenames:
            entry = here / name
            if entry.is_symlink():
                continue
            if name == "pyvenv.cfg" or here.name in ("bin", "Scripts"):
                _rewrite_text(entry, pairs)


def _rewrite_text(path: Path, pairs: list[tuple[str, str]]) -> None:
    if path.stat().st_size > _MAX_TEXT_BYTES:
        return
    data = path.read_bytes()
    if b"\0" in data:
        return
    updated = data
    for old, new in pairs:
        replacement = new.encode("utf-8")
        flags = re.IGNORECASE if os.name == "nt" else 0
        updated = re.sub(re.escape(old.encode("utf-8")) + rb"(?![\w.-])", lambda _m: replacement, updated, flags=flags)
    if updated == data:
        return
    tmp = _tmp_path(path)
    tmp.write_bytes(updated)
    shutil.copymode(path, tmp)
    os.replace(tmp, path)


def _relink(link: Path, target: str) -> None:
    tmp = _tmp_path(link)
    if os.path.lexists(tmp):
        tmp.unlink()
    os.symlink(target, tmp, target_is_directory=os.path.isdir(target))
    os.replace(tmp, link)


def _tmp_path(path: Path) -> Path:
    return path.with_name(f"{path.name}.tape-deck-move.tmp")


def _write_json_atomic(path: Path, payload: Any) -> None:
    tmp = _tmp_path(path)
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _warn(message: str) -> None:
    print(f"[tape-deck] {message}", file=sys.stderr, flush=True)
