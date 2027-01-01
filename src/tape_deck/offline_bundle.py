"""Tape Deck's own offline bundle: acemusic, the music model weights and whatever else is in its models folder.

The weights are used where they are or copied into the data folder. The parts that kakunouko knows go through it, checked
against the app's lock, so only the weights and an acemusic of another version depend on the hashes in the bundle's list.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tarfile
import zipfile
from pathlib import Path
from typing import Any, Callable

from . import kit_store
from .client import AceMusicError, AceMusicManager, _parse_semver, is_windows, windows_no_window_kwargs
from .constants import DOWNLOAD_PAGE_PATH, LIBRARY_ORIGIN
from .data_folder import DataFolderError, copy_file, digest_on_disk, put_in_place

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


def _weights(root: Path, manifest: dict[str, Any]) -> list[tuple[Path, dict[str, Any], Path]]:
    """File, row and path below the models folder of all that kakunouko does not know."""
    models_dir = _models_dir(root, manifest)
    known = {Path(row["path"]) for row in kit_store.components().values() if row["kind"] == "model"}
    found = [(file, row, file.relative_to(models_dir)) for file, row in _files(root, manifest) if file.is_relative_to(models_dir)]
    return [entry for entry in found if entry[2] not in known]


def inspect(path: Path, manager: AceMusicManager) -> dict[str, Any]:
    """The report of kakunouko, with the weights added and without a complaint about another acemusic."""
    folder, manifest = path.parent, read(path)
    root, own = folder.resolve(), manager.paths.root / "models"
    _files(root, manifest)
    weights = sum(file.stat().st_size for file, _, _ in _weights(root, manifest))
    try:
        report = kit_store.kit().inspect_bundle(path)
    except Exception as exc:
        if getattr(exc, "key", "") != "bundle.empty":
            raise
        report = {"folder": str(folder), "items": [], "missing": [], "pack_folder": ""}
    present = manager.paths.models_dir == _models_dir(root, manifest)
    report["items"] = [
        *(item for item in report["items"] if not (item["id"] == "acemusic" and item.get("issue"))),
        {"id": WEIGHTS, "kind": "model", "size": weights, "included": True, "present": present},
    ]
    report["ready"] = not any(item.get("issue") and not item["present"] for item in report["items"])
    # The page asks whether to copy the weights or to use them in the bundle.
    report |= {"copy_bytes": 0 if present else weights, "model_folder": str(own), "free": shutil.disk_usage(manager.paths.root).free}
    return report


def _models_dir(root: Path, manifest: dict[str, Any]) -> Path:
    return _inside(root, manifest.get("models_dir", "models"))


def load(
    path: Path,
    manager: AceMusicManager,
    *,
    copy: bool = False,
    origin: str = LIBRARY_ORIGIN,
    step: Callable[[dict[str, Any]], None] = lambda progress: None,
    cancelled: Callable[[], bool] = lambda: False,
) -> Path:
    """Check the bundle, install its acemusic, and return the folder with the weights for the caller to use."""
    manifest = read(path, origin)
    root = path.parent.resolve()
    models_dir = _models_dir(root, manifest)
    if not models_dir.is_dir():
        raise AceMusicError(f"Offline bundle missing models directory: {models_dir}")
    files = _files(root, manifest)

    def reading(stage: str, file: Path) -> Callable[[int], None]:
        done = 0

        def advance(count: int) -> None:
            nonlocal done
            if cancelled():
                raise InterruptedError("Cancelled")
            done += count
            step({"stage": stage, "file": file.name, "bytes_done": done, "bytes_total": file.stat().st_size, "rate": 0})

        advance(0)
        return advance

    for file, row in files:
        if row.get("sha256") and digest_on_disk(file, reading("verify", file)).hex() != str(row["sha256"]).lower():
            raise AceMusicError(f"Offline bundle file is damaged; copy or download it again: {row['path']}")
    kit_store.copy_models(models_dir, cancelled, include_music_model=False)

    binary = manifest.get("binary") or {}
    archive = _inside(root, binary["path"]) if binary.get("path") else None
    pinned = kit_store.components().get("acemusic")
    if pinned and archive and archive.is_file() and kit_store.sha256(archive) == pinned["files"][0]["sha256"]:
        kit_store.kit().import_bundle(root, progress=step, cancelled=cancelled)
        manager.install_binary(force=True, progress_cb=lambda message: None)
    elif archive and archive.is_file():
        _install_other(archive, manager)
    if not copy:
        return models_dir

    own = manager.paths.root / "models"
    weights = [entry for entry in _weights(root, manifest) if not _same(entry[0], own / entry[2])]
    need, free = sum(file.stat().st_size for file, _, _ in weights), shutil.disk_usage(manager.paths.root).free
    if need > free:
        amounts = {"need": f"{need / 1e9:.1f}", "free": f"{free / 1e9:.1f}"}
        raise DataFolderError("space", f"Not enough space in {own}: {amounts['need']} GB needed, {amounts['free']} GB free", path=own, **amounts)
    for file, row, relative in weights:
        target = own / relative
        working = target.with_name(f".{target.name}.copying")
        target.parent.mkdir(parents=True, exist_ok=True)
        working.unlink(missing_ok=True)
        try:
            read_now = copy_file(file, working, reading("copy", file)).hex()
            if row.get("sha256") and read_now != str(row["sha256"]).lower():
                raise AceMusicError(f"Offline bundle file is damaged; copy or download it again: {row['path']}")
            put_in_place(working, target)
        finally:
            working.unlink(missing_ok=True)
    return own


def _same(file: Path, copy: Path) -> bool:
    """An import that was stopped goes on where it was."""
    return copy.is_file() and copy.stat().st_size == file.stat().st_size and kit_store.sha256(copy) == kit_store.sha256(file)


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
