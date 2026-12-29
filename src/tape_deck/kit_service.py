"""What the environment page and `tape-deck components` do with kakunouko, and what the engine needs done after it."""

from __future__ import annotations

import sys
import threading
from pathlib import Path
from typing import Any, Callable

from . import kit_store, offline_bundle
from .audio_tagger import finish_local_audio_tagger
from .client import AceMusicManager, _parse_semver
from .data_folder import DataFolderError
from .stems import STEM_MODELS, finish_stem_model, server_in_place

METHODS = frozenset({
    "status", "install", "repair", "model.choose", "mirrors.get", "mirrors.set", "locations.get", "locations.check",
    "locations.set", "locations.move", "bundle.inspect", "bundle.import", "bundle.create", "usage", "clean", "checkup",
    "diagnostics",
})
# These take files away or replace them, so nothing may be using them.
NEED_QUIET = frozenset({"repair", "locations.move", "clean"})
_CHANGING = frozenset({"model.choose", "locations.set", "locations.move", "bundle.import"})


def in_place(manager: AceMusicManager) -> dict[str, Path]:
    """What the engine finds where it looks although kakunouko did not put it there, by id."""
    found, pinned = {}, kit_store.components().get("acemusic")
    program = manager.detect_binary()
    if program and pinned and (_parse_semver(manager.binary_version()) or (0, 0, 0)) >= _parse_semver(pinned["version"]):
        found["acemusic"] = program
    if server := server_in_place():
        found["audiocpp-server"] = server
    return found


def _have(manager: AceMusicManager, method: str) -> dict[str, Path]:
    """What `method` must leave alone. A repair looks at a program of the pinned version, which it can compare."""
    here = in_place(manager)
    known = kit_store.usable()
    if method == "repair" and "acemusic" in here and _parse_semver(manager.binary_version()) == _parse_semver(kit_store.require("acemusic")["version"]):
        del here["acemusic"]
    return {ident: path for ident, path in here.items() if ident not in known}


def fetch(manager: AceMusicManager, method: str, feature: str, **options: Any) -> None:
    """Install or repair a feature, without fetching what an earlier version installed."""
    if method == "install":
        kit_store.take_over(manager.paths.models_dir)
    wanted = kit_store.without(feature, _have(manager, method))
    if wanted:
        kit_store.kit().call(method, feature=wanted, **options)
    settle(manager, engine=feature == "engine")


def status(manager: AceMusicManager, feature: str) -> list[dict[str, Any]]:
    rows = kit_store.kit().status(feature)
    here = in_place(manager)
    return [
        row | {"state": "ready", "path": str(here[row["id"]]), "download_bytes": 0, "disk_bytes": 0}
        if row["id"] in here and row["state"] not in ("ready", "unverified") else row
        for row in rows
    ]


def checkup(manager: AceMusicManager, feature: str, **options: Any) -> list[dict[str, Any]]:
    """Kakunouko knows nothing of what is in place without it, and would call that missing and look for room and a source."""
    have = _have(manager, "checkup")
    wanted = kit_store.without(feature, have)
    rows = kit_store.kit().call("checkup", feature=wanted or feature, **options)
    return [
        row for row in rows
        if row["values"].get("component") not in have and (wanted or not row["key"].startswith(("source.", "disk.")))
    ] + [
        {"key": "component.ready", "level": "ok", "values": {"component": ident, "path": str(have[ident])}}
        for ident in kit_store.features()[feature] if ident in have
    ]


def settle(manager: AceMusicManager, *, engine: bool = False) -> None:
    """Put what kakunouko has to where the engine looks for it; `engine` also replaces the acemusic that is there."""
    here, models_dir = kit_store.usable(), manager.paths.models_dir
    if "acemusic" in here and (engine or not manager.paths.acemusic_bin.is_file()):
        manager.install_binary(force=True, progress_cb=lambda message: None)
    try:
        for model_id in STEM_MODELS:
            if model_id in here and ("audiocpp-server" in here or server_in_place()):
                finish_stem_model(models_dir, model_id, here)
        if "panns-mnv2" in here:
            finish_local_audio_tagger(models_dir, here["panns-mnv2"])
    except (OSError, DataFolderError) as exc:
        # An offline bundle may be on a disk that cannot be written.
        print(f"[components] Could not write to {models_dir}: {exc}", file=sys.stderr, flush=True)
    manager.invalidate_addons_cache()


class KitService:
    """`manager` gives the current one, `use_weights` makes a folder the one with the music model."""

    def __init__(self, manager: Callable[[], AceMusicManager], use_weights: Callable[[Path], None], busy: Callable[[], bool]):
        self.manager, self.use_weights, self.busy = manager, use_weights, busy
        self._running: dict[Any, threading.Event] = {}
        self._looked: Path | None = None

    def begin(self, ident: Any) -> None:
        """Called before the thread of a call starts, so that a cancel right after it is not lost."""
        self._running[ident] = threading.Event()

    def cancel(self, ident: Any) -> None:
        if event := self._running.get(ident):
            event.set()

    @property
    def active(self) -> bool:
        return bool(self._running)

    def call(self, ident: Any, method: str, params: dict[str, Any], progress: Callable[[dict[str, Any]], None]) -> dict[str, Any]:
        stop = self._running.get(ident) or threading.Event()
        try:
            return {"result": self._call(method, params, progress, stop.is_set)}
        except Exception as exc:
            return {"problem": kit_store.problem_of(exc)}
        finally:
            self._running.pop(ident, None)

    def _call(self, method: str, params: dict[str, Any], progress: Any, cancelled: Callable[[], bool]) -> Any:
        if method not in METHODS:
            raise ValueError(f"Unknown method: {method}")
        if method in NEED_QUIET and self.busy():
            raise DataFolderError("jobs", "Wait until the running jobs are finished.")
        manager = self.manager()
        if method == "status" and self._looked != manager.paths.models_dir:
            kit_store.take_over(manager.paths.models_dir)
            self._looked = manager.paths.models_dir
        own = offline_bundle.find(Path(params["path"])) if method in ("bundle.inspect", "bundle.import") else None
        if own and method == "bundle.inspect":
            return offline_bundle.inspect(own, manager)
        if own:
            self.load_bundle(own, copy=not params.get("reference"), step=progress, cancelled=cancelled)
            return None
        if method == "status":
            return status(manager, params["feature"])
        if method in ("install", "repair"):
            fetch(manager, method, progress=progress, cancelled=cancelled, **params)
            return {}
        if method == "checkup":
            return checkup(manager, progress=progress, cancelled=cancelled, **params)
        result = kit_store.kit().call(method, progress=progress, cancelled=cancelled, **params)
        if method in _CHANGING:
            settle(manager)
        return result

    def load_bundle(self, path: Path, *, copy: bool = False, **options: Any) -> None:
        """`copy` puts the music model into the data folder; otherwise it is used in the bundle."""
        self.use_weights(offline_bundle.load(path, self.manager(), copy=copy, **options))
        settle(self.manager())
