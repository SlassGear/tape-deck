"""Tape Deck's own offline bundle: acemusic, the music model weights and whatever else is in its models folder.

The weights are used where they are. The parts that kakunouko knows go through it, checked against the app's lock, so
only the weights and an acemusic of another version depend on the hashes in the bundle's list.
"""

from __future__ import annotations

import json
import os
import subprocess
import tarfile
import zipfile
from pathlib import Path
from typing import Any, Callable

from . import kit_store
from .client import AceMusicError, AceMusicManager, _parse_semver, is_windows, windows_no_window_kwargs
from .constants import DOWNLOAD_PAGE_PATH, LIBRARY_ORIGIN

SCHEMA = "tape-deck-offline-bundle"
WEIGHTS = "ace-music-weights"  # Shown by the environment page beside the components.


def find(path: Path) -> Path | None:
    """The list of a Tape Deck bundle: `path` itself, or in that folder. None for a bundle made by kakunouko."""
    candidates = sorted([*path.glob("*.json"), *path.glob("tape-deck-offline/*.json")]) if path.is_dir() else [path]
    for file in candidates:
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("schema") == SCHEMA:
            return file
    return None


def read(path: Path, origin: str = LIBRARY_ORIGIN) -> dict[str, Any]:
    if not path.is_file():
        raise AceMusicError(f"Offline bundle manifest not found: {path}")
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise AceMusicError(f"Invalid JSON manifest: {exc}") from exc
    schema = manifest.get("schema") if isinstance(manifest, dict) else None
    if schema == "ace-offline-bundle":
        raise AceMusicError(
            "This offline bundle is from ACE Music Studio 0.1.0 and no longer imports. "
            "Download a Tape Deck offline bundle (0.2.0 or newer) from "
            f"{origin}{DOWNLOAD_PAGE_PATH} and import its tape-deck-offline-*.json."
        )
    if schema != SCHEMA or manifest.get("schema_version") != 1:
        raise AceMusicError(f"Unsupported bundle schema: {schema!r}")
    return manifest


def _inside(root: Path, relative: Any) -> Path:
    path = (root / str(relative)).resolve()
    if not path.is_relative_to(root):
        raise AceMusicError(f"Offline bundle names a file outside its folder: {relative}")
    return path


def _files(root: Path, manifest: dict[str, Any]) -> list[tuple[Path, dict[str, Any]]]:
    """Every listed file, after a look at presence and size."""
    rows = list(manifest.get("models") or [])
    binary = manifest.get("binary")
    if isinstance(binary, dict) and binary.get("path") and _inside(root, binary["path"]).is_file():
        rows.append(binary)  # Bundles without it hold only weights.
    found = []
    for row in rows:
        path = _inside(root, row["path"])
        if not path.is_file():
            raise AceMusicError(f"Offline bundle missing model file: {row['path']}")
        if row.get("size") is not None and path.stat().st_size != row["size"]:
            raise AceMusicError(f"Model file size mismatch: {row['path']}")
        found.append((path, row))
    return found


def inspect(path: Path, manager: AceMusicManager) -> dict[str, Any]:
    """The report of kakunouko, with the weights added and without a complaint about another acemusic."""
    folder = path.parent
    files = _files(folder.resolve(), read(path))
    weights = sum(file.stat().st_size for file, _ in files)
    try:
        report = kit_store.kit().inspect_bundle(path)
    except Exception as exc:
        if getattr(exc, "key", "") != "bundle.empty":
            raise
        report = {"folder": str(folder), "items": [], "missing": [], "model_folder": "", "pack_folder": "", "free": None}
    report["items"] = [
        *(item for item in report["items"] if not (item["id"] == "acemusic" and item.get("issue"))),
        {"id": WEIGHTS, "kind": "model", "size": weights, "included": True,
         "present": manager.paths.models_dir == _models_dir(folder.resolve(), read(path))},
    ]
    report["ready"] = not any(item.get("issue") and not item["present"] for item in report["items"])
    report["copy_bytes"] = 0  # Everything stays in the bundle.
    return report


def _models_dir(root: Path, manifest: dict[str, Any]) -> Path:
    return _inside(root, manifest.get("models_dir", "models"))


def load(
    path: Path,
    manager: AceMusicManager,
    *,
    origin: str = LIBRARY_ORIGIN,
    say: Callable[[str], None] = lambda message: None,
    cancelled: Callable[[], bool] = lambda: False,
) -> Path:
    """Check the bundle, install its acemusic, and return the folder with the weights for the caller to use."""
    manifest = read(path, origin)
    root = path.parent.resolve()
    models_dir = _models_dir(root, manifest)
    if not models_dir.is_dir():
        raise AceMusicError(f"Offline bundle missing models directory: {models_dir}")
    files = _files(root, manifest)
    for number, (file, row) in enumerate(files, 1):
        say(f"Checking {file.name} ({number}/{len(files)})")
        if row.get("sha256") and kit_store.sha256(file, cancelled) != str(row["sha256"]).lower():
            raise AceMusicError(f"Offline bundle file is damaged; copy or download it again: {row['path']}")

    binary = manifest.get("binary") or {}
    archive = _inside(root, binary["path"]) if binary.get("path") else None
    pinned = kit_store.components().get("acemusic")
    if pinned and archive and archive.is_file() and kit_store.sha256(archive) == pinned["files"][0]["sha256"]:
        say("Installing acemusic")
        # With `reference`: models of the bundle are used in it, like its weights.
        kit_store.kit().import_bundle(root, reference=True, cancelled=cancelled)
        manager.install_binary(force=True, progress_cb=say)
    elif archive and archive.is_file():
        _install_other(archive, manager)
    return models_dir


def _install_other(archive: Path, manager: AceMusicManager) -> None:
    """The acemusic of an older bundle, when none or an older one is here. Bundles for another system have none to use."""
    target = manager.paths.acemusic_bin
    working = target.with_name(f".new-{target.name}")
    working.parent.mkdir(parents=True, exist_ok=True)
    try:
        if is_windows() and archive.suffix.lower() == ".zip":
            with zipfile.ZipFile(archive) as zf:
                member = next((n for n in zf.namelist() if Path(n).name.lower() == "acemusic.exe"), None)
                if member is None:
                    return
                working.write_bytes(zf.read(member))
        elif not is_windows() and archive.name.endswith(".tar.gz"):
            with tarfile.open(archive, "r:gz") as tf:
                stream = tf.extractfile("acemusic")
                if stream is None:
                    return
                working.write_bytes(stream.read())
            working.chmod(0o755)
        else:
            return
        if target.is_file():
            current, bundled = _parse_semver(manager.binary_version(refresh=True)), _parse_semver(_version(working))
            if current and (bundled is None or bundled <= current):
                return
        os.replace(working, target)
        manager._binary_version_cache = None
    finally:
        working.unlink(missing_ok=True)


def _version(program: Path) -> str:
    try:
        return subprocess.run([str(program), "--version"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5,
                              **windows_no_window_kwargs(force=True)).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
