"""What the environment page and `tape-deck components` do with kakunouko, and what the engine needs done after it."""

from __future__ import annotations

import sys
import threading
from pathlib import Path
from typing import Any, Callable

from . import kit_store, offline_bundle
from .audio_tagger import finish_local_audio_tagger
from .client import AceMusicManager
from .stems import STEM_MODELS, finish_stem_model

METHODS = frozenset({
    "status", "install", "repair", "model.choose", "mirrors.get", "mirrors.set", "locations.get", "locations.check",
    "locations.set", "locations.move", "bundle.inspect", "bundle.import", "bundle.create", "usage", "clean", "checkup",
    "diagnostics",
})
# These take files away or replace them, so nothing may be using them.
NEED_QUIET = frozenset({"repair", "locations.move", "clean"})
_CHANGING = frozenset({"install", "repair", "model.choose", "locations.move", "bundle.import"})


def settle(manager: AceMusicManager, *, engine: bool = False) -> None:
    """Put what kakunouko has to where the engine looks for it; `engine` also replaces the acemusic that is there."""
    here, models_dir = kit_store.usable(), manager.paths.models_dir
    if "acemusic" in here and (engine or not manager.paths.acemusic_bin.is_file()):
        manager.install_binary(force=True, progress_cb=lambda message: None)
    try:
        for model_id in STEM_MODELS:
            if model_id in here and "audiocpp-server" in here:
                finish_stem_model(models_dir, model_id, here)
        if "panns-mnv2" in here:
            finish_local_audio_tagger(models_dir, here["panns-mnv2"])
    except OSError as exc:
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
            raise RuntimeError("Wait until the running jobs are finished.")
        manager = self.manager()
        if method == "status" and self._looked != manager.paths.models_dir:
            kit_store.take_over(manager.paths.models_dir)
            self._looked = manager.paths.models_dir
        own = offline_bundle.find(Path(params["path"])) if method in ("bundle.inspect", "bundle.import") else None
        if own and method == "bundle.inspect":
            return offline_bundle.inspect(own, manager)
        if own:
            self.load_bundle(own, say=lambda text: progress({"stage": "verify", "file": text, "bytes_done": 0, "bytes_total": 0, "rate": 0}),
                             cancelled=cancelled)
            return None
        result = kit_store.kit().call(method, progress=progress, cancelled=cancelled, **params)
        if method in _CHANGING:
            settle(manager, engine=method in ("install", "repair") and params.get("feature") == "engine")
        return result

    def load_bundle(self, path: Path, **options: Any) -> None:
        self.use_weights(offline_bundle.load(path, self.manager(), **options))
        kit_store.take_over(self.manager().paths.models_dir)
        settle(self.manager())
