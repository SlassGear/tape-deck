"""What the environment page and `tape-deck components` do with kakunouko, and what the engine needs done after it."""

from __future__ import annotations

import os
import sys
import threading
from pathlib import Path
from typing import Any, Callable

from . import kit_store, offline_bundle
from .audio_tagger import finish_local_audio_tagger
from .client import AceMusicManager, _parse_semver
from .data_folder import DataFolderError, refuse_program_folder
from .stems import STEM_MODELS, finish_stem_model, server_in_place

METHODS = frozenset({
    "status", "install", "repair", "model.choose", "mirrors.get", "mirrors.set", "locations.get", "locations.check",
    "locations.set", "locations.move", "bundle.inspect", "bundle.import", "bundle.create", "usage", "clean", "checkup",
    "diagnostics", "release.check",
})
# These take files away or replace them, so nothing may be using them.
NEED_QUIET = frozenset({"repair", "locations.move", "clean"})
_CHANGING = frozenset({"model.choose", "locations.set", "locations.move", "bundle.import"})
_CHOOSING = frozenset({"model.choose", "locations.set", "locations.move", "bundle.create"})  # A place for files that must stay.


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


def resolve_kit_bundle_dir(path: Path) -> Path:
    """Unwrap an outer cloud-drive release folder holding a native `tape-deck-offline/` kakunouko bundle."""
    nested = path / "tape-deck-offline"
    if path.is_dir() and nested.is_dir() and not (path / "models").is_dir() and not offline_bundle.find(path):
        return nested
    return path


_resolve_kit_bundle_dir = resolve_kit_bundle_dir


def sidecar_models_dir(
    manager: AceMusicManager,
    models_dir: Path | None = None,
    *,
    music_dir: Path | None = None,
) -> Path:
    """Where Tape Deck writes audio.cpp / audio-tagger sidecars without mutating shared kakunouko model trees."""
    target = (models_dir or manager.paths.models_dir).resolve()
    root = manager.paths.root.resolve()
    if target.is_relative_to(root):
        return target
    if music_dir is not None and target == music_dir.resolve():
        return manager.paths.root / "models"
    prefix_parts = tuple(os.path.normcase(part) for part in Path(kit_store.MUSIC_MODEL_PREFIX).parts)
    if len(target.parts) >= len(prefix_parts):
        tail = tuple(os.path.normcase(part) for part in target.parts[-len(prefix_parts):])
        if tail == prefix_parts:
            return manager.paths.root / "models"
    return target


def fetch(
    manager: AceMusicManager,
    method: str,
    feature: str,
    *,
    use_weights: Callable[[Path], None] | None = None,
    switch_weights: bool | None = None,
    **options: Any,
) -> None:
    """Install or repair a feature, without fetching what an earlier version installed."""
    if method == "install":
        kit_store.take_over(
            manager.paths.models_dir,
            include_music_model=(feature == kit_store.MUSIC_MODEL_FEATURE),
        )
    wanted = kit_store.without(feature, _have(manager, method))
    if wanted:
        kit_store.kit().call(method, feature=wanted, **options)
    should_switch = (feature == kit_store.MUSIC_MODEL_FEATURE) if switch_weights is None else bool(switch_weights)
    settle(manager, engine=feature == "engine", use_weights=use_weights, switch_weights=should_switch)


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


def settle(
    manager: AceMusicManager,
    *,
    engine: bool = False,
    use_weights: Callable[[Path], None] | None = None,
    switch_weights: bool = False,
) -> None:
    """Put what kakunouko has to where the engine looks for it; `engine` also replaces the acemusic that is there."""
    here, models_dir = kit_store.usable(), manager.paths.models_dir
    if "acemusic" in here and (engine or not manager.paths.acemusic_bin.is_file()):
        manager.install_binary(force=True, progress_cb=lambda message: None)
    music_parts = kit_store.features().get(kit_store.MUSIC_MODEL_FEATURE, [])
    music_dir = kit_store.music_model_dir(here)
    if music_dir is not None:
        if use_weights is not None and (switch_weights or not manager.detect_models_status()["ready"]):
            use_weights(music_dir)
            models_dir = music_dir
    elif music_parts and all(ident in here for ident in music_parts):
        prefix = f"{kit_store.MUSIC_MODEL_PREFIX}/"
        comps = kit_store.components()
        try:
            for ident in music_parts:
                rel = comps[ident]["path"].removeprefix(prefix)
                kit_store.place(here[ident], models_dir / rel)
        except (OSError, DataFolderError) as exc:
            print(f"[components] Could not write music model to {models_dir}: {exc}", file=sys.stderr, flush=True)
    sidecar_root = sidecar_models_dir(manager, models_dir, music_dir=music_dir)
    try:
        for model_id in STEM_MODELS:
            if model_id in here and ("audiocpp-server" in here or server_in_place()):
                finish_stem_model(sidecar_root, model_id, here)
        if "panns-mnv2" in here:
            finish_local_audio_tagger(sidecar_root, here["panns-mnv2"])
    except (OSError, DataFolderError) as exc:
        # An offline bundle may be on a disk that cannot be written.
        print(f"[components] Could not write to {sidecar_root}: {exc}", file=sys.stderr, flush=True)
    manager.invalidate_addons_cache()


def deploy_with_kakunouko(
    manager: AceMusicManager,
    *,
    source: str = "huggingface",
    pypi_mirror: str = "default",
    precision: str | None = None,
    use_weights: Callable[[Path], None] | None = None,
    progress: Callable[[dict[str, Any]], None] | None = None,
    status_cb: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
    skip_binary: bool = False,
    force_binary: bool = False,
    skip_download: bool = False,
    skip_setup: bool = False,
    dry_run: bool = False,
    with_drafter: bool = False,
) -> None:
    """Shared one-click deploy orchestration for both desktop `setup.deploy` and CLI `tape-deck deploy`."""
    def say(message: str) -> None:
        if status_cb is not None:
            status_cb(message)

    kit_opts: dict[str, Any] = {}
    if progress is not None:
        kit_opts["progress"] = progress
    if cancelled is not None:
        kit_opts["cancelled"] = cancelled

    if not skip_binary:
        say("Installing official acemusic binary ...")
        if force_binary:
            manager.install_binary(force=True, progress_cb=status_cb)
        else:
            fetch(manager, "install", "engine", use_weights=use_weights, **kit_opts)

    if not skip_download:
        non_int8 = precision not in (None, "", "int8")
        if dry_run:
            manager.download_models(
                source=source,
                precision=precision,
                dry_run=True,
                progress_cb=status_cb,
            )
        elif non_int8:
            expected_variant = "lm" if precision == "bf16" else f"lm-{precision}"
            models_st = manager.detect_models_status()
            if models_st["ready"] and expected_variant in models_st.get("lm_variants", ()):
                say("ACE-Music-V1-Flash weights already ready; skipping download")
            else:
                say("Downloading ACE-Music-V1-Flash weights ...")
                manager.download_models(
                    source=source,
                    precision=precision,
                    progress_cb=status_cb,
                )
        else:
            kit_music = kit_store.music_model_dir()
            models_st = manager.detect_models_status()
            has_non_int8 = models_st["ready"] and any(v != "lm-int8" for v in models_st.get("lm_variants", ()))
            if kit_music is not None:
                settle(manager, use_weights=use_weights)
                say("ACE-Music-V1-Flash weights already ready; skipping download")
            elif precision in (None, "") and has_non_int8:
                say("ACE-Music-V1-Flash weights already ready; skipping download")
            else:
                say("Downloading ACE-Music-V1-Flash weights ...")
                fetch(
                    manager,
                    "install",
                    kit_store.MUSIC_MODEL_FEATURE,
                    use_weights=use_weights,
                    **kit_opts,
                )

    if not dry_run:
        say("Provisioning CPU ONNX audio tagger (~20 MB) ...")
        try:
            fetch(manager, "install", "tagger", use_weights=use_weights, **kit_opts)
        except InterruptedError:
            raise
        except Exception as exc:
            print(f"[deploy] Warning: failed to provision CPU ONNX audio tagger: {exc}", file=sys.stderr, flush=True)

    if not skip_setup:
        say("Preparing Python & GPU inference runtime ...")
        setup_kwargs: dict[str, Any] = {
            "pypi_mirror": pypi_mirror,
            "progress_cb": status_cb,
        }
        if with_drafter:
            setup_kwargs["with_drafter"] = True
        if cancelled is not None:
            setup_kwargs["cancelled"] = cancelled
        manager.setup_runtime(**setup_kwargs)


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
        chosen = params.get("path") or params.get("folder")
        if chosen and (method in _CHOOSING or method == "bundle.import" and params.get("reference")):
            refuse_program_folder(chosen)
        manager = self.manager()
        if method == "status" and self._looked != manager.paths.models_dir:
            kit_store.take_over(manager.paths.models_dir)
            self._looked = manager.paths.models_dir
        if method in ("bundle.inspect", "bundle.import"):
            raw_path = Path(params["path"])
            own = offline_bundle.find(raw_path)
            if own and method == "bundle.inspect":
                return offline_bundle.inspect(own, manager)
            if own:
                self.load_bundle(own, copy=not params.get("reference"), step=progress, cancelled=cancelled)
                return None
            resolved = resolve_kit_bundle_dir(raw_path)
            if resolved != raw_path:
                params = {**params, "path": str(resolved)}
        if method == "status":
            return status(manager, params["feature"])
        if method in ("install", "repair"):
            fetch(manager, method, progress=progress, cancelled=cancelled, use_weights=self.use_weights, **params)
            return {}
        if method == "checkup":
            return checkup(manager, progress=progress, cancelled=cancelled, **params)
        result = kit_store.kit().call(method, progress=progress, cancelled=cancelled, **params)
        if method in _CHANGING:
            settle(manager, use_weights=self.use_weights, switch_weights=True)
        return result

    def load_bundle(self, path: Path, *, copy: bool = False, **options: Any) -> None:
        """`copy` puts the music model into the data folder; otherwise it is used in the bundle."""
        if not copy:
            refuse_program_folder(path)
        self.use_weights(offline_bundle.load(path, self.manager(), copy=copy, **options))
        settle(self.manager(), use_weights=self.use_weights)
