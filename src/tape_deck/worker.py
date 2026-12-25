"""Persistent JSON-RPC worker for Tape Deck Electron desktop app."""

from __future__ import annotations

import argparse
import atexit
import json
import math
import os
import re
import secrets
import shutil
import signal
import struct
import sys
import threading
import time
import urllib.request
import uuid
import wave
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from .abc_skeleton import generate_abc_skeleton
from .audio_tagger import get_tagger_status, install_local_audio_tagger
from .catalog import TemplateLibrary
from .client import AceMusicError, AceMusicManager, ProjectPaths, windows_no_window_kwargs
from .constants import APP_VERSION, DOWNLOAD_PAGE_PATH, UPDATE_SCHEMA, UPDATE_URL
from .gpu import read_gpu_memory
from .home_move import finish_move
from .knowledge import get_knowledge_payload
from .musician import (
    compile_modular_composition,
    compile_musician_recipe,
    get_musician_catalog,
)
from .sfx import process_sfx_audio
from .style_reverse import (
    DEFAULT_REVERSE_ENABLED,
    DEFAULT_REVERSE_PRIORITY,
    detect_local_ai_clis,
    normalize_reverse_enabled,
    normalize_reverse_priority,
    resolve_style_reverse_pipeline,
    test_openai_compatible_provider,
)


def _slugify(text: str, max_len: int = 36) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    return (slug[:max_len].strip("-") or "track")


# Shaped like the scores of the engine: a melody voice, an instrument voice and section comments.
FIXTURE_SCORE = """X:1
T:
M:4/4
L:1/16
Q:1/4=108
V: Vocal clef=treble name="Vocal Melody" snm="Vocal"
V: Ins clef=treble name="Ins Melody" snm="Inst."
K:C
% intro
V: Vocal
"C"z16|"G"z16|
V: Ins
c4e4g4c'4|b4g4d4B4|
% verse
V: Vocal
"Am"A4c4e8|"F"f4e4c8|
V: Ins
A4z4E8|F4z4C8|
"""


def _job_progress(
    stage: str,
    rendered: float = 0.0,
    target: float = 0.0,
    *,
    take: int = 1,
    writes_score: bool = False,
    bars: int | None = None,
) -> dict[str, Any]:
    """stage: queued, starting, planning, score or render, and only what the engine has reported."""
    return {
        "stage": stage,
        "rendered_seconds": float(rendered),
        "target_seconds": float(target),
        "take": take,
        "writes_score": writes_score,
        "bars": bars,
    }


def _track_ids(params: dict[str, Any]) -> set[str]:
    ids = params.get("ids")
    if not isinstance(ids, list) or not ids:
        raise AceMusicError("No tracks selected")
    return {str(i) for i in ids}


def _fmt_mmss(seconds: float) -> str:
    total = max(0, int(round(float(seconds))))
    mins, secs = divmod(total, 60)
    return f"{mins}:{secs:02d}"


def _generate_fixture_retake_wav(
    parent_path: Path,
    dest: Path,
    at_seconds: float,
    bpm: int = 108,
    variant: int = 0,
    seed: int = 0,
) -> float:
    """Keep the first `at_seconds` frames of a parent WAV and synthesize a distinct new suffix."""
    sr = 44100
    nchannels = 2
    sampwidth = 2
    prefix_bytes = b""
    prefix_frames = 0
    total_target_frames = int(sr * max(at_seconds + 1.5, 4.0))

    if parent_path.is_file():
        try:
            with wave.open(str(parent_path), "rb") as rf:
                p_ch = rf.getnchannels()
                p_sw = rf.getsampwidth()
                p_sr = rf.getframerate()
                p_frames = rf.getnframes()
                if p_sw == 2 and p_ch in (1, 2) and p_sr > 0 and p_frames > 0:
                    sr = p_sr
                    nchannels = p_ch
                    sampwidth = p_sw
                    prefix_frames = min(p_frames, max(1, int(sr * at_seconds)))
                    prefix_bytes = rf.readframes(prefix_frames)
                    remaining = max(int(sr * 1.5), p_frames - prefix_frames)
                    total_target_frames = min(int(sr * 6.0), prefix_frames + remaining)
        except Exception:
            prefix_bytes = b""
            prefix_frames = 0

    suffix_frames = max(int(sr * 1.5), total_target_frames - prefix_frames)
    progressions = [
        [
            (329.63, 415.30, 493.88),  # E major
            (277.18, 329.63, 415.30),  # C# minor
            (220.00, 277.18, 329.63),  # A major
            (246.94, 311.13, 369.99),  # B major
        ],
        [
            (349.23, 440.00, 523.25),  # F major
            (293.66, 349.23, 440.00),  # D minor
            (233.08, 293.66, 349.23),  # Bb major
            (261.63, 329.63, 392.00),  # C major
        ],
        [
            (392.00, 493.88, 587.33),  # G major
            (329.63, 392.00, 493.88),  # E minor
            (261.63, 329.63, 392.00),  # C major
            (293.66, 369.99, 440.00),  # D major
        ],
        [
            (311.13, 392.00, 466.16),  # Eb major
            (261.63, 311.13, 392.00),  # C minor
            (207.65, 261.63, 311.13),  # Ab major
            (233.08, 293.66, 349.23),  # Bb major
        ],
    ]
    chords = progressions[(variant + (seed % len(progressions))) % len(progressions)]
    semitone_shift = ((seed // 7 + variant * 3) % 5) - 2
    pitch_scale = 2.0 ** (semitone_shift / 12.0)

    suffix_buf = bytearray()
    chord_len = max(1, suffix_frames // len(chords))
    fade_in_frames = max(1, int(sr * 0.03))
    fade_out_frames = max(1, int(sr * 0.08))
    pack_fmt = "<h" if nchannels == 1 else "<hh"
    for i in range(suffix_frames):
        t = (prefix_frames + i) / sr
        c_idx = min(len(chords) - 1, i // chord_len)
        f1, f2, f3 = chords[c_idx]
        env = min(1.0, i / fade_in_frames) * min(1.0, (suffix_frames - i) / fade_out_frames)
        pulse = 0.68 + 0.32 * math.sin(2 * math.pi * (bpm / 60.0) * t)
        sample = (
            0.27 * math.sin(2 * math.pi * f1 * pitch_scale * t)
            + 0.23 * math.sin(2 * math.pi * f2 * pitch_scale * t)
            + 0.19 * math.sin(2 * math.pi * f3 * pitch_scale * t)
        ) * env * pulse
        val = max(-32767, min(32767, int(sample * 24000)))
        if nchannels == 1:
            suffix_buf.extend(struct.pack(pack_fmt, val))
        else:
            suffix_buf.extend(struct.pack(pack_fmt, val, val))

    dest.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(dest), "wb") as wf:
        wf.setnchannels(nchannels)
        wf.setsampwidth(sampwidth)
        wf.setframerate(sr)
        if prefix_bytes:
            wf.writeframes(prefix_bytes)
        wf.writeframes(bytes(suffix_buf))

    total_frames = prefix_frames + suffix_frames
    return total_frames / sr


def _generate_fixture_wav(dest: Path, duration: float = 4.0, bpm: int = 100, variant: int = 0) -> float:
    """Create a pleasant synthetic chord progression WAV for zero-GPU CI/E2E tests."""
    sr = 44100
    dur = max(1.5, min(float(duration), 6.0))
    total_frames = int(sr * dur)
    progressions = [
        [
            (261.63, 329.63, 392.00),  # C major
            (220.00, 261.63, 329.63),  # A minor
            (174.61, 220.00, 261.63),  # F major
            (196.00, 246.94, 293.66),  # G major
        ],
        [
            (293.66, 369.99, 440.00),  # D major
            (246.94, 293.66, 369.99),  # B minor
            (196.00, 246.94, 293.66),  # G major
            (220.00, 277.18, 329.63),  # A major
        ],
    ]
    chords = progressions[variant % len(progressions)]
    dest.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(dest), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        chord_len = max(1, total_frames // len(chords))
        for i in range(total_frames):
            t = i / sr
            c_idx = min(len(chords) - 1, i // chord_len)
            f1, f2, f3 = chords[c_idx]
            env = min(1.0, (i % chord_len) / (sr * 0.04)) * min(1.0, (total_frames - i) / (sr * 0.08))
            pulse = 0.7 + 0.3 * math.sin(2 * math.pi * (bpm / 60.0) * t)
            sample = (
                0.28 * math.sin(2 * math.pi * f1 * t)
                + 0.22 * math.sin(2 * math.pi * f2 * t)
                + 0.18 * math.sin(2 * math.pi * f3 * t)
            ) * env * pulse
            val = max(-32767, min(32767, int(sample * 24000)))
            frames.extend(struct.pack("<hh", val, val))
        wf.writeframes(bytes(frames))
    return dur


MAX_TRACK_RECIPE_BYTES = 512 * 1024


def _clean_track_recipe(raw: Any) -> dict[str, Any] | None:
    """Recipe kept with a track so it can be edited again: the composition and where its style came from."""
    if raw is None:
        return None
    if not isinstance(raw, dict) or not isinstance(raw.get("composition"), dict):
        raise AceMusicError("track.generate recipe requires a composition object")
    recipe: dict[str, Any] = {"version": 1, "composition": raw["composition"]}
    if isinstance(raw.get("reference"), dict):
        recipe["reference"] = raw["reference"]
    encoded = json.dumps(recipe, ensure_ascii=False)
    if len(encoded.encode("utf-8")) > MAX_TRACK_RECIPE_BYTES:
        raise AceMusicError("track.generate recipe is too large")
    return json.loads(encoded)


class StudioWorker:
    """Stateful desktop backend speaking newline-delimited JSON-RPC on stdin/stdout."""

    def __init__(
        self,
        home_dir: Path,
        bundled_showcase_dir: Path | None = None,
        *,
        fixture_mode: bool = False,
    ) -> None:
        self.home_dir = home_dir.expanduser().resolve()
        self.home_dir.mkdir(parents=True, exist_ok=True)
        self.bundled_showcase_dir = bundled_showcase_dir
        self.fixture_mode = fixture_mode

        self.settings_file = self.home_dir / "studio_settings.json"
        self.tracks_index_file = self.home_dir / "tracks_index.json"
        self.custom_presets_file = self.home_dir / "custom_presets.json"
        self.settings = self._load_settings()
        self.tracks: list[dict[str, Any]] = self._load_tracks()
        self.custom_presets: list[dict[str, Any]] = self._load_custom_presets()

        self._lock = threading.RLock()
        self._shutting_down = threading.Event()
        self._shutdown_done = False
        self.jobs: list[dict[str, Any]] = []
        self._cancel_events: dict[str, threading.Event] = {}
        # Jobs that make music, in the order they were sent: the first one renders, the others wait.
        self._audio_queue: list[str] = []
        self._audio_turn = threading.Condition(self._lock)
        self._gpu_memory: list[dict[str, Any]] = []
        self._gpu_probe_at = 0.0
        self._gpu_probing = False
        self.update_info: dict[str, Any] | None = None
        self._reverse_caps_cache: tuple[float, dict[str, Any]] | None = None

        self.manager = self._build_manager()
        online_enabled = self.settings.get("online_library_enabled", True) and not fixture_mode
        custom_origin = os.environ.get("TAPE_DECK_LIBRARY_ORIGIN") or self.settings.get("library_origin")
        self.library = TemplateLibrary(
            home_dir=self.home_dir,
            bundled_dir=self.bundled_showcase_dir,
            origin=custom_origin or None,
            enabled=bool(online_enabled or bool(os.environ.get("TAPE_DECK_LIBRARY_ORIGIN"))),
        )
        # Background non-blocking refresh of online library & update notice
        if self.library.enabled:
            self.library.refresh_async(force=False)
        if not fixture_mode and self.settings.get("check_updates", True):
            threading.Thread(target=self._check_updates, daemon=True).start()
        # Auto-start local GPU service alongside desktop app (unless an external service is
        # already running, local models are not deployed yet, or disabled via env var).
        if not fixture_mode and os.environ.get("TAPE_DECK_NO_AUTOSTART", "").lower() not in ("1", "true", "yes"):
            threading.Thread(target=self._auto_start_service_on_launch, name="ace-service-autostart", daemon=True).start()

    def _rebuild_manager(self) -> None:
        with self._lock:
            old_mgr = getattr(self, "manager", None)
            custom_models = self.settings.get("models_dir") or ""
            models_path = Path(custom_models).expanduser().resolve() if custom_models else None
            paths = ProjectPaths.discover(root=self.home_dir, models_dir=models_path)
            port = int(self.settings.get("port") or 23765)
            if old_mgr is not None:
                with old_mgr._service_lock:
                    if old_mgr._starting or old_mgr._start_proc is not None:
                        # Update paths/port in place while a startup is active so we never
                        # drop _owns_service / _start_proc / _start_done ownership.
                        paths.ensure_dirs()
                        old_mgr.paths = paths
                        old_mgr.port = port
                        if self._shutting_down.is_set():
                            old_mgr.request_shutdown()
                        return
            new_mgr = AceMusicManager(paths=paths, port=port)
            if old_mgr is not None:
                with old_mgr._service_lock:
                    new_mgr._owns_service = old_mgr._owns_service
                    new_mgr._external_service_detected = old_mgr._external_service_detected
                    new_mgr._start_proc = old_mgr._start_proc
                if self._shutting_down.is_set():
                    new_mgr.request_shutdown()
            self.manager = new_mgr

    def _auto_start_service_on_launch(self) -> None:
        if self._shutting_down.is_set():
            return
        try:
            svc = self.manager.service_status()
            if svc.get("running"):
                with self.manager._service_lock:
                    if not self.manager._owns_service:
                        self.manager._external_service_detected = True
                return
            bin_path = self.manager.detect_binary()
            py_path = self.manager.detect_runtime_python()
            models = self.manager.detect_models_status()
            if not (bin_path and py_path and models.get("ready")):
                return
            if self._shutting_down.is_set():
                return
            with self._lock:
                precision = self.settings.get("precision") or None
                staged = bool(self.settings.get("staged", False))
            job, _cancel = self._create_job("service", "Auto-starting local ACE Music GPU service")
            try:
                self._update_job(job["id"], message="Loading LM, DiT, and Audio Decoder onto GPU ...")
                self.manager.start_service(precision=precision, staged=staged, managed=True)
                if self._shutting_down.is_set():
                    self.manager.cleanup_owned_service()
                    self._update_job(job["id"], status="cancelled", message="Cancelled during shutdown", finished_at=time.time())
                    return
                self._update_job(job["id"], status="complete", message="Service ready", finished_at=time.time())
            except Exception as exc:
                if self._shutting_down.is_set():
                    self._update_job(job["id"], status="cancelled", message="Cancelled during shutdown", finished_at=time.time())
                else:
                    self._update_job(job["id"], status="failed", error=str(exc), finished_at=time.time())
        except Exception as exc:
            print(f"[worker] Auto-start service check failed: {exc}", file=sys.stderr, flush=True)

    def shutdown(self) -> None:
        """Gracefully cancel jobs and stop the local service ONLY if this app started it."""
        with self._lock:
            if self._shutdown_done:
                return
            self._shutdown_done = True
            self._shutting_down.set()
            for ev in self._cancel_events.values():
                ev.set()
            self._audio_turn.notify_all()
        if not self.fixture_mode:
            self.manager.cleanup_owned_service()

    def _load_settings(self) -> dict[str, Any]:
        defaults: dict[str, Any] = {
            "models_dir": "",
            "model_source": "huggingface",
            "pypi_mirror": "tsinghua",
            "precision": "",
            "staged": False,
            "port": 23765,
            "online_library_enabled": True,
            "library_origin": "",
            "check_updates": True,
            "style_reverse_priority": list(DEFAULT_REVERSE_PRIORITY),
            "style_reverse_enabled": dict(DEFAULT_REVERSE_ENABLED),
            "style_reverse_provider": "local-tagger",
            "style_reverse_cli": "auto",
            "style_reverse_api_base": "",
            "style_reverse_api_key": "",
            "style_reverse_model": "",
            "sheetsage2_dir": "",
        }
        saved: dict[str, Any] = {}
        if self.settings_file.is_file():
            try:
                loaded = json.loads(self.settings_file.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    saved = loaded
                    defaults.update(saved)
            except Exception:
                pass

        has_saved_priority = "style_reverse_priority" in saved
        has_saved_enabled = "style_reverse_enabled" in saved
        legacy_provider = str(saved.get("style_reverse_provider") or "").strip().lower()
        saved_api_base = str(defaults.get("style_reverse_api_base") or "").strip()
        saved_model = str(defaults.get("style_reverse_model") or "").strip()

        if (
            not has_saved_priority
            and not has_saved_enabled
            and legacy_provider == "openai-compatible"
            and saved_api_base
            and saved_model
        ):
            priority = ["openai-compatible", "local-tagger", "local-cli"]
            enabled = {
                "local-tagger": True,
                "local-cli": False,
                "openai-compatible": True,
            }
        else:
            priority = normalize_reverse_priority(defaults.get("style_reverse_priority"))
            enabled = normalize_reverse_enabled(defaults.get("style_reverse_enabled"))

        defaults["style_reverse_priority"] = priority
        defaults["style_reverse_enabled"] = enabled
        ordered = resolve_style_reverse_pipeline(priority, enabled)
        defaults["style_reverse_provider"] = ordered[0] if ordered else "local-tagger"
        return defaults

    def _save_settings(self) -> None:
        with self._lock:
            tmp = self.settings_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.settings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            if os.name != "nt":
                try:
                    os.chmod(tmp, 0o600)
                except OSError:
                    pass
            tmp.replace(self.settings_file)

    def _load_tracks(self) -> list[dict[str, Any]]:
        if not self.tracks_index_file.is_file():
            return []
        try:
            data = json.loads(self.tracks_index_file.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return [t for t in data if isinstance(t, dict) and Path(t.get("audio_path", "")).is_file()]
        except Exception:
            pass
        return []

    def _save_tracks(self) -> None:
        tmp = self.tracks_index_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.tracks, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(self.tracks_index_file)

    def _load_custom_presets(self) -> list[dict[str, Any]]:
        if not self.custom_presets_file.is_file():
            return []
        try:
            data = json.loads(self.custom_presets_file.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return [p for p in data if isinstance(p, dict) and p.get("id") and isinstance(p.get("composition"), dict)]
        except Exception:
            pass
        return []

    def _save_custom_presets(self) -> None:
        tmp = self.custom_presets_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.custom_presets, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(self.custom_presets_file)

    def _build_manager(self) -> AceMusicManager:
        with self._lock:
            custom_models = self.settings.get("models_dir") or ""
            port = int(self.settings.get("port") or 23765)
        models_path = Path(custom_models).expanduser().resolve() if custom_models else None
        paths = ProjectPaths.discover(root=self.home_dir, models_dir=models_path)
        return AceMusicManager(paths=paths, port=port)

    def _check_updates(self) -> None:
        try:
            req = urllib.request.Request(UPDATE_URL, headers={"User-Agent": f"Tape-Deck/{APP_VERSION}"})
            with urllib.request.urlopen(req, timeout=8.0) as resp:
                data = json.loads(resp.read(65536).decode("utf-8"))
            if data.get("schema") == UPDATE_SCHEMA and isinstance(data.get("version"), str):
                if data["version"] != APP_VERSION:
                    with self._lock:
                        self.update_info = {
                            "version": data["version"],
                            "notes": str(data.get("notes", "")),
                            "url": f"{self.library.origin}{DOWNLOAD_PAGE_PATH}",
                        }
        except Exception:
            pass

    def _create_job(self, kind: str, label: str, extra: dict[str, Any] | None = None) -> tuple[dict[str, Any], threading.Event]:
        jid = uuid.uuid4().hex[:12]
        job: dict[str, Any] = {
            "id": jid,
            "kind": kind,
            "label": label,
            "status": "running",
            "message": "",
            "progress": _job_progress("starting"),
            "plan": None,
            "error": None,
            "result": None,
            "started_at": time.time(),
            "finished_at": None,
        }
        if extra:
            job.update(extra)
        cancel = threading.Event()
        with self._lock:
            self.jobs.insert(0, job)
            # A job that is not finished is never dropped: it could not be shown or cancelled any more.
            self.jobs = [
                j for i, j in enumerate(self.jobs) if i < 30 or j["status"] in ("running", "queued")
            ]
            known = {j["id"] for j in self.jobs}
            self._cancel_events = {k: v for k, v in self._cancel_events.items() if k in known}
            self._cancel_events[jid] = cancel
        return job, cancel

    def _start_audio_job(self, job: dict[str, Any], cancel: threading.Event, render: Callable[[], None]) -> None:
        """Render jobs one after the other. The engine queues songs too, but it would mix the takes of
        two jobs, and a waiting job could not be told from one that has begun."""
        jid = job["id"]
        with self._lock:
            waits = bool(self._audio_queue)
            self._audio_queue.append(jid)
            if waits:
                self._update_job(jid, status="queued", progress=_job_progress("queued"))

        def _run() -> None:
            try:
                with self._audio_turn:
                    while self._audio_queue[0] != jid and not cancel.is_set():
                        self._audio_turn.wait()
                    if cancel.is_set():
                        self._update_job(jid, status="cancelled", message="Cancelled", results=[], finished_at=time.time())
                        return
                    if waits:
                        self._update_job(jid, status="running", progress=_job_progress("starting"), started_at=time.time())
                render()
            finally:
                with self._audio_turn:
                    self._audio_queue.remove(jid)
                    self._audio_turn.notify_all()

        threading.Thread(target=_run, daemon=True).start()

    def _gpu_memory_now(self) -> list[dict[str, Any]]:
        """Last known video memory. Measured in the background at most every 3 s: `state` must not wait."""
        with self._lock:
            due = not self._gpu_probing and time.monotonic() - self._gpu_probe_at >= 3.0
            if due and not self.fixture_mode and not self._shutting_down.is_set():
                self._gpu_probing = True
                threading.Thread(target=self._probe_gpu_memory, daemon=True).start()
            return [dict(g) for g in self._gpu_memory]

    def _probe_gpu_memory(self) -> None:
        found = read_gpu_memory()
        with self._lock:
            self._gpu_memory = found or []
            # A computer without nvidia-smi does not get it while Tape Deck runs.
            self._gpu_probe_at = time.monotonic() if found is not None else float("inf")
            self._gpu_probing = False

    def _update_job(self, jid: str, **fields: Any) -> None:
        with self._lock:
            for job in self.jobs:
                if job["id"] == jid:
                    job.update(fields)
                    return

    def _get_reverse_capabilities(self, *, force: bool = False) -> dict[str, Any]:
        now = time.monotonic()
        with self._lock:
            if not force and self._reverse_caps_cache is not None:
                ts, cached = self._reverse_caps_cache
                if (now - ts) < 30.0:
                    return cached
            models_dir = self.manager.paths.models_dir
        caps = {
            "cli": detect_local_ai_clis(),
            "tagger": get_tagger_status(models_dir),
        }
        with self._lock:
            self._reverse_caps_cache = (time.monotonic(), caps)
        return caps

    def state(self) -> dict[str, Any]:
        doc = self.manager.doctor()
        if self.fixture_mode:
            doc["fixture_mode"] = True
            doc["ready_to_generate"] = True
            doc["service_readiness"] = "ready"
            doc["service_running"] = True
        else:
            doc["fixture_mode"] = False
        doc["reverse_capabilities"] = self._get_reverse_capabilities()

        with self._lock:
            busy = any(j["status"] in ("running", "queued") for j in self.jobs)
            jobs_copy = [dict(j) for j in self.jobs]
            # state is polled every 0.8-3.5 s: recipes stay out of it and are read with track.recipe.
            tracks_copy = [
                {**{k: v for k, v in t.items() if k != "recipe"}, "has_recipe": bool(t.get("recipe"))}
                for t in self.tracks
            ]
            upd = dict(self.update_info) if self.update_info else None
            settings_copy = dict(self.settings)
            api_key_set = bool(str(settings_copy.get("style_reverse_api_key") or "").strip())
            settings_copy["style_reverse_api_key"] = ""
            settings_copy["style_reverse_api_key_set"] = api_key_set

        sample_dirs = [self.home_dir / "outputs" / "musician_samples"]
        if self.bundled_showcase_dir:
            sample_dirs.append(self.bundled_showcase_dir.parent / "musician_samples")

        musician_cat = get_musician_catalog(samples_dirs=sample_dirs)
        with self._lock:
            musician_cat["custom_presets"] = [dict(p) for p in self.custom_presets]

        return {
            "app_version": APP_VERSION,
            "home_dir": str(self.home_dir),
            "busy": busy,
            "setup": doc,
            "settings": settings_copy,
            "jobs": jobs_copy,
            "tracks": tracks_copy,
            "library": self.library.snapshot(),
            "musician": musician_cat,
            "gpu_memory": self._gpu_memory_now(),
            "knowledge": get_knowledge_payload(),
            "update": upd,
        }

    def handle(self, method: str, params: dict[str, Any]) -> Any:
        if method == "state":
            return self.state()

        if method == "setup.check":
            return self.state()

        if method == "setup.set":
            with self._lock:
                for key in (
                    "models_dir",
                    "model_source",
                    "pypi_mirror",
                    "precision",
                    "staged",
                    "port",
                    "online_library_enabled",
                    "library_origin",
                    "check_updates",
                    "style_reverse_priority",
                    "style_reverse_enabled",
                    "style_reverse_provider",
                    "style_reverse_cli",
                    "style_reverse_api_base",
                    "style_reverse_model",
                    "sheetsage2_dir",
                ):
                    if key in params:
                        self.settings[key] = params[key]
                if (
                    "style_reverse_provider" in params
                    and "style_reverse_priority" not in params
                    and "style_reverse_enabled" not in params
                ):
                    prov_req = str(params.get("style_reverse_provider") or "").strip().lower()
                    cur_prio = normalize_reverse_priority(self.settings.get("style_reverse_priority"))
                    cur_en = normalize_reverse_enabled(self.settings.get("style_reverse_enabled"))
                    if prov_req == "openai-compatible":
                        self.settings["style_reverse_priority"] = normalize_reverse_priority(
                            ["openai-compatible", *cur_prio]
                        )
                        cur_en["openai-compatible"] = True
                        self.settings["style_reverse_enabled"] = cur_en
                    elif prov_req in ("cli", "local-cli"):
                        self.settings["style_reverse_priority"] = normalize_reverse_priority(
                            ["local-cli", *cur_prio]
                        )
                        cur_en["local-cli"] = True
                        self.settings["style_reverse_enabled"] = cur_en
                    elif prov_req in ("local-tagger", "local-mir"):
                        self.settings["style_reverse_priority"] = normalize_reverse_priority(
                            ["local-tagger", *cur_prio]
                        )
                        self.settings["style_reverse_enabled"] = cur_en
                norm_prio = normalize_reverse_priority(self.settings.get("style_reverse_priority"))
                norm_en = normalize_reverse_enabled(self.settings.get("style_reverse_enabled"))
                self.settings["style_reverse_priority"] = norm_prio
                self.settings["style_reverse_enabled"] = norm_en
                ordered = resolve_style_reverse_pipeline(norm_prio, norm_en)
                self.settings["style_reverse_provider"] = ordered[0] if ordered else "local-tagger"
                if "models_dir" in params:
                    self._reverse_caps_cache = None
                if params.get("style_reverse_api_key_clear"):
                    self.settings["style_reverse_api_key"] = ""
                elif "style_reverse_api_key" in params:
                    new_api_key = str(params.get("style_reverse_api_key") or "").strip()
                    if new_api_key:
                        self.settings["style_reverse_api_key"] = new_api_key
                self._save_settings()
                self._rebuild_manager()
                online_lib_enabled = bool(self.settings.get("online_library_enabled", True))
            if "library_origin" in params or "online_library_enabled" in params:
                origin = params.get("library_origin") or os.environ.get("TAPE_DECK_LIBRARY_ORIGIN") or None
                self.library.origin = (origin or self.library.origin).rstrip("/")
                self.library.enabled = online_lib_enabled
            return self.state()

        if method == "setup.auto":
            # Auto-detect existing local installation (e.g. developer checkout or ~/.tape-deck)
            candidates = [
                self.home_dir / "models",
                Path.home() / ".tape-deck" / "models",
                Path.home() / ".local" / "share" / "acemusic" / "models",
            ]
            for cand in candidates:
                st = self.manager.detect_models_status(cand)
                if st["ready"]:
                    with self._lock:
                        self.settings["models_dir"] = str(cand)
                        self._save_settings()
                        self._rebuild_manager()
                    break
            return self.state()

        if method == "setup.importOfflineBundle":
            manifest_path = Path(str(params.get("manifest_path") or "")).expanduser().resolve()
            if not manifest_path.is_file():
                raise AceMusicError(f"Offline bundle manifest not found: {manifest_path}")
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except Exception as exc:
                raise AceMusicError(f"Invalid JSON manifest: {exc}") from exc
            if manifest.get("schema") == "ace-offline-bundle":
                raise AceMusicError(
                    "This offline bundle is from ACE Music Studio 0.1.0 and no longer imports. "
                    "Download a Tape Deck offline bundle (0.2.0 or newer) from "
                    f"{self.library.origin}{DOWNLOAD_PAGE_PATH} and import its tape-deck-offline-*.json."
                )
            if manifest.get("schema") != "tape-deck-offline-bundle" or manifest.get("schema_version") != 1:
                raise AceMusicError(
                    f"Unsupported bundle schema: {manifest.get('schema')!r}"
                )

            bundle_root = manifest_path.parent
            # Verify listed model files & point models_dir in-place (zero copy)
            models_rel = manifest.get("models_dir", "models")
            models_dir = (bundle_root / models_rel).resolve()
            if not models_dir.is_dir():
                raise AceMusicError(f"Offline bundle missing models directory: {models_dir}")
            for rec in manifest.get("models", []):
                fpath = (bundle_root / rec["path"]).resolve()
                if not fpath.is_file():
                    raise AceMusicError(f"Offline bundle missing model file: {rec['path']}")
                if rec.get("size") is not None and fpath.stat().st_size != rec["size"]:
                    raise AceMusicError(f"Model file size mismatch: {rec['path']}")

            # Install bundled native binary archive if matching current OS
            bin_rec = manifest.get("binary")
            if isinstance(bin_rec, dict) and bin_rec.get("path"):
                archive_path = (bundle_root / bin_rec["path"]).resolve()
                if archive_path.is_file():
                    import platform as _plat
                    import tarfile as _tarfile
                    import zipfile as _zipfile

                    is_win = _plat.system() == "Windows"
                    if is_win and archive_path.suffix.lower() == ".zip":
                        with _zipfile.ZipFile(archive_path, "r") as zf:
                            member = next((n for n in zf.namelist() if Path(n).name.lower() == "acemusic.exe"), None)
                            if member:
                                dest_bin = self.manager.paths.acemusic_bin
                                dest_bin.parent.mkdir(parents=True, exist_ok=True)
                                dest_bin.write_bytes(zf.read(member))
                    elif (not is_win) and archive_path.name.endswith(".tar.gz"):
                        with _tarfile.open(archive_path, "r:gz") as tf:
                            ext = tf.extractfile("acemusic")
                            if ext:
                                dest_bin = self.manager.paths.acemusic_bin
                                dest_bin.parent.mkdir(parents=True, exist_ok=True)
                                dest_bin.write_bytes(ext.read())
                                dest_bin.chmod(0o755)

            with self._lock:
                self.settings["models_dir"] = str(models_dir)
                self._save_settings()
                self._rebuild_manager()
            return self.state()

        if method == "setup.deploy":
            with self._lock:
                source = str(params.get("source") or self.settings.get("model_source") or "huggingface")
                pypi_mirror = str(params.get("pypi_mirror") or self.settings.get("pypi_mirror") or "tsinghua")
                precision = params.get("precision") or self.settings.get("precision") or None
            job, _cancel = self._create_job("deploy", f"Deploy ACE-Music-V1-Flash ({source})")

            def _run_deploy() -> None:
                try:
                    self._update_job(job["id"], message="Installing official acemusic binary ...")
                    self.manager.install_binary(
                        progress_cb=lambda m: self._update_job(job["id"], message=m)
                    )
                    self._update_job(job["id"], message="Preparing Python & GPU inference runtime ...")
                    self.manager.setup_runtime(
                        pypi_mirror=pypi_mirror,
                        progress_cb=lambda m: self._update_job(job["id"], message=m),
                    )
                    self._update_job(job["id"], message="Downloading ACE-Music-V1-Flash weights ...")
                    self.manager.download_models(
                        source=source,
                        precision=precision,
                        progress_cb=lambda m: self._update_job(job["id"], message=m),
                    )
                    self._update_job(
                        job["id"],
                        status="complete",
                        message="Deployment complete",
                        finished_at=time.time(),
                    )
                except Exception as exc:
                    self._update_job(
                        job["id"],
                        status="failed",
                        error=str(exc),
                        finished_at=time.time(),
                    )

            threading.Thread(target=_run_deploy, daemon=True).start()
            return self.state()

        if method == "setup.serviceStart":
            if self.fixture_mode:
                return self.state()
            with self._lock:
                precision = params.get("precision") or self.settings.get("precision") or None
                staged = bool(params.get("staged", self.settings.get("staged", False)))
            job, _cancel = self._create_job("service", "Starting local ACE Music GPU service")

            def _run_start() -> None:
                try:
                    self._update_job(job["id"], message="Loading LM, DiT, and Audio Decoder onto GPU ...")
                    self.manager.start_service(precision=precision, staged=staged, managed=True)
                    self._update_job(
                        job["id"],
                        status="complete",
                        message="Service ready",
                        finished_at=time.time(),
                    )
                except Exception as exc:
                    self._update_job(
                        job["id"],
                        status="failed",
                        error=str(exc),
                        finished_at=time.time(),
                    )

            threading.Thread(target=_run_start, daemon=True).start()
            return self.state()

        if method == "setup.serviceStop":
            # A song that waits or renders would start the engine again.
            with self._audio_turn:
                for jid in self._audio_queue:
                    if ev := self._cancel_events.get(jid):
                        ev.set()
                self._audio_turn.notify_all()
            if not self.fixture_mode:
                self.manager.stop_service()
            return self.state()

        if method == "setup.logs":
            log_path = self.manager.service_log_path()
            tail = int(params.get("tail", 120))
            if not log_path.is_file():
                return {"path": str(log_path), "text": ""}
            lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
            return {"path": str(log_path), "text": "\n".join(lines[-tail:])}

        if method == "library.refresh":
            self.library.refresh(force=True)
            return self.state()

        if method == "library.downloadAudio":
            entry_id = str(params.get("id") or "")
            path = self.library.ensure_audio(entry_id)
            return {"id": entry_id, "audio_path": str(path), "state": self.state()}

        if method == "musician.compile":
            recipe = params.get("recipe")
            if not isinstance(recipe, dict):
                raise AceMusicError("musician.compile requires a recipe object")
            prompt_lang = str(params.get("prompt_lang") or "en")
            return compile_musician_recipe(recipe, prompt_lang=prompt_lang)

        if method == "musician.compileModular":
            comp = params.get("composition")
            if not isinstance(comp, dict):
                raise AceMusicError("musician.compileModular requires a composition object")
            prompt_lang = str(params.get("prompt_lang") or "en")
            return compile_modular_composition(comp, prompt_lang=prompt_lang)

        if method == "musician.generateAbcSkeleton":
            comp = params.get("composition")
            if not isinstance(comp, dict):
                raise AceMusicError("musician.generateAbcSkeleton requires a composition object")
            return generate_abc_skeleton(comp)

        if method == "musician.savePreset":
            name = str(params.get("name") or "").strip()[:80]
            composition = params.get("composition")
            if not name or not isinstance(composition, dict):
                raise AceMusicError("musician.savePreset requires non-empty name and composition")
            pid = str(params.get("id") or "").strip() or f"custom-{uuid.uuid4().hex[:8]}"
            record = {
                "id": pid,
                "name": name,
                "summary": str(params.get("summary") or "").strip()[:160],
                "icon": str(params.get("icon") or "sparkles"),
                "accent": str(params.get("accent") or "#38bdf8"),
                "composition": composition,
                "updated_at": datetime.now().isoformat(timespec="seconds"),
            }
            with self._lock:
                self.custom_presets = [p for p in self.custom_presets if p.get("id") != pid]
                self.custom_presets.insert(0, record)
                self._save_custom_presets()
            return {"preset": record, "state": self.state()}

        if method == "musician.deletePreset":
            pid = str(params.get("id") or "").strip()
            with self._lock:
                self.custom_presets = [p for p in self.custom_presets if p.get("id") != pid]
                self._save_custom_presets()
            return self.state()

        if method == "track.generate":
            prompt = str(params.get("prompt") or "").strip()
            if not prompt:
                raise AceMusicError("Prompt description cannot be empty")
            title = str(params.get("title") or "").strip() or prompt[:48]
            lyrics = str(params.get("lyrics") or "")
            creation_mode = str(params.get("creation_mode") or "").strip().lower()
            if creation_mode not in ("instrumental", "vocal", "sfx"):
                creation_mode = "instrumental"
            sfx_post = params.get("sfx_post") if isinstance(params.get("sfx_post"), dict) else {}
            duration_raw = params.get("duration")
            if duration_raw not in (None, "", 0):
                d_val = max(1.0, min(600.0, float(duration_raw)))
                duration: float | int | None = round(d_val, 2) if d_val < 15.0 else int(round(d_val))
            else:
                duration = None
            bpm = int(params["bpm"]) if params.get("bpm") not in (None, "") else None
            keyscale = str(params.get("keyscale") or "").strip() or None
            timesignature = int(params.get("timesignature") or 4)
            base_seed = int(params["seed"]) if params.get("seed") not in (None, "") else None
            language = str(params.get("language") or "").strip() or None
            abc = False if creation_mode == "sfx" else bool(params.get("abc", False))
            plan_caption = str(params.get("plan_caption") or "").strip() or (prompt if creation_mode == "sfx" else None)
            plan_caption_prompt = True if creation_mode == "sfx" else bool(params.get("plan_caption_prompt", False))
            sampler = str(params.get("sampler") or "").strip() or None
            steps = int(params["steps"]) if params.get("steps") not in (None, "") else None
            sampling = params.get("sampling") if isinstance(params.get("sampling"), dict) else None
            cfg_scale = float(params["cfg_scale"]) if params.get("cfg_scale") not in (None, "") else None
            score = str(params.get("score") or "").strip() or None
            score_semitones = int(params["score_semitones"]) if params.get("score_semitones") not in (None, "") else None
            score_octaves = int(params["score_octaves"]) if params.get("score_octaves") not in (None, "") else None
            user_direction = str(params.get("user_direction") or "").strip()
            recipe = _clean_track_recipe(params.get("recipe"))

            # Suno-style default 2 takes (1, 2, or 4)
            take_count = int(params.get("take_count") if params.get("take_count") not in (None, "") else 2)
            take_count = max(1, min(4, take_count))
            take_strategy = str(params.get("take_strategy") or "twin-seeds")
            if take_strategy not in ("twin-seeds", "safe-vs-creative"):
                take_strategy = "twin-seeds"

            fmt = str(params.get("format") or "mp3").lower()
            if self.fixture_mode:
                fmt = "wav"
            genre_key = str(params.get("genre_key") or "custom")
            template_id = params.get("template_id")

            batch_id = uuid.uuid4().hex[:12]
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            labels = ["Take A", "Take B", "Take C", "Take D"]
            job_label = f"{title} (×{take_count})" if take_count > 1 else title
            job, cancel = self._create_job(
                "generate",
                job_label,
                {"batch_id": batch_id, "take_count": take_count, "take_strategy": take_strategy},
            )

            writes_score = bool(abc or score)

            def _take_progress(idx: int, stage: str, rendered: float = 0.0, target: float = 0.0, **more: Any) -> dict[str, Any]:
                return _job_progress(
                    stage, rendered, target or float(duration or 0), take=idx + 1, writes_score=writes_score, **more
                )

            def _resolve_take_config(idx: int) -> dict[str, Any]:
                if base_seed is not None and base_seed >= 0:
                    take_seed = base_seed if idx == 0 else (base_seed + 101 * idx)
                else:
                    take_seed = secrets.randbits(31)

                take_sampling = json.loads(json.dumps(sampling)) if sampling else None
                take_plan_cap = plan_caption
                take_plan_lock = plan_caption_prompt
                variant_tag = "twin"

                if take_count > 1 and take_strategy == "safe-vs-creative" and creation_mode != "sfx":
                    if idx % 2 == 0:
                        variant_tag = "safe"
                        take_plan_cap = take_plan_cap or prompt
                        take_plan_lock = True
                        take_sampling = take_sampling or {}
                        take_sampling.setdefault("music", {})["temperature"] = 0.85
                        take_sampling.setdefault("plan", {})["temperature"] = 0.85
                    else:
                        variant_tag = "creative"
                        take_plan_cap = None
                        take_plan_lock = False
                        take_sampling = take_sampling or {}
                        take_sampling.setdefault("music", {})["temperature"] = 1.15
                        take_sampling.setdefault("plan", {})["temperature"] = 1.12

                return {
                    "idx": idx,
                    "label": labels[idx] if idx < len(labels) else f"Take {idx + 1}",
                    "variant": variant_tag,
                    "seed": take_seed,
                    "sampling": take_sampling,
                    "plan_caption": take_plan_cap,
                    "plan_caption_prompt": take_plan_lock,
                }

            def _render_single_take(cfg: dict[str, Any]) -> dict[str, Any] | None:
                t0 = time.monotonic()
                track_id = uuid.uuid4().hex[:12]
                suffix = f"_take{chr(65 + cfg['idx'])}" if take_count > 1 else ""
                filename = f"{ts}_{_slugify(title)}{suffix}_{track_id[:6]}.{fmt}"
                out_path = self.manager.paths.tracks_dir / filename
                take_title = f"{title}" if take_count == 1 else f"{title} · {cfg['label']}"

                if self.fixture_mode:
                    fixture_target = duration or 90
                    self._update_job(
                        job["id"],
                        message=f"Generating {cfg['label']} ({cfg['idx'] + 1}/{take_count}) ...",
                        plan={
                            "bpm": bpm or 108,
                            "keyscale": keyscale or "C major",
                            "timesignature": timesignature,
                            "duration": fixture_target,
                            "caption": f"Fixture musical arrangement ({cfg['variant']}) for: {prompt}",
                        },
                    )
                    for stage in ("planning", *(("score",) if writes_score else ()), "render"):
                        self._update_job(job["id"], progress=_take_progress(cfg["idx"], stage, 0.0, float(fixture_target)))
                        time.sleep(0.1)
                    if cancel.is_set():
                        return None
                    actual_dur = _generate_fixture_wav(
                        out_path, duration=min(float(fixture_target), 4.0), bpm=bpm or 108, variant=cfg["idx"]
                    )
                    sfx_dsp_info: dict[str, Any] | None = None
                    if creation_mode == "sfx":
                        sfx_dsp_info = process_sfx_audio(
                            out_path,
                            trim_silence=bool(sfx_post.get("trim_silence", True)),
                            fade_edges=bool(sfx_post.get("fade_edges", True)),
                            normalize=bool(sfx_post.get("normalize", True)),
                        )
                        if sfx_dsp_info.get("processed") and sfx_dsp_info.get("final_duration"):
                            actual_dur = float(sfx_dsp_info["final_duration"])
                    elapsed = time.monotonic() - t0
                    return {
                        "id": track_id,
                        "session_id": f"fixture-gen-{uuid.uuid4().hex[:8]}",
                        "batch_id": batch_id,
                        "take_index": cfg["idx"],
                        "take_count": take_count,
                        "take_label": cfg["label"],
                        "take_variant": cfg["variant"],
                        "take_strategy": take_strategy,
                        "creation_mode": creation_mode,
                        "sfx_dsp": sfx_dsp_info,
                        "user_direction": user_direction,
                        "title": take_title,
                        "base_title": title,
                        "prompt": prompt,
                        "lyrics": lyrics,
                        "instrumental": not bool(lyrics.strip()) or all(
                            ln.strip().startswith("[") and ln.strip().endswith("]")
                            for ln in lyrics.splitlines()
                            if ln.strip()
                        ),
                        "genre_key": genre_key,
                        "template_id": template_id,
                        "audio_path": str(out_path),
                        "filename": out_path.name,
                        "format": "wav",
                        "duration": fixture_target,
                        "duration_seconds": round(actual_dur, 2),
                        "elapsed_seconds": round(elapsed, 2),
                        "bpm": bpm or 108,
                        "keyscale": keyscale or "C major",
                        "timesignature": timesignature,
                        "seed": cfg["seed"],
                        "plan": {
                            "bpm": bpm or 108,
                            "keyscale": keyscale or "C major",
                            "timesignature": timesignature,
                            "duration": fixture_target,
                            "caption": f"Fixture musical arrangement ({cfg['variant']}) for: {prompt}",
                        },
                        "score_abc": score or (FIXTURE_SCORE if abc else None),
                        "score_path": None,
                        "favorite": False,
                        "created_at": datetime.now().isoformat(timespec="seconds"),
                    }

                def on_event(ev: dict[str, Any]) -> None:
                    stage = ev.get("stage")
                    prefix = f"[{cfg['label']} {cfg['idx'] + 1}/{take_count}] " if take_count > 1 else ""
                    if stage == "queued":
                        self._update_job(
                            job["id"], progress=_take_progress(cfg["idx"], "queued"), message=f"{prefix}Waiting for GPU queue ..."
                        )
                    elif stage in ("planning", "score", "render"):
                        self._update_job(job["id"], progress=_take_progress(cfg["idx"], stage, bars=ev.get("bars")))
                    elif stage == "plan":
                        self._update_job(job["id"], plan=ev["plan"], message=f"{prefix}Musical plan ready ...")
                    elif stage == "audio":
                        self._update_job(
                            job["id"],
                            progress=_take_progress(cfg["idx"], "render", ev["rendered_seconds"], ev["target_seconds"]),
                            message=f"{prefix}Rendering audio {ev['rendered_seconds']:.1f}s / {ev['target_seconds']:.0f}s ...",
                        )

                with self._lock:
                    staged_flag = bool(self.settings.get("staged", False))
                res = self.manager.generate(
                    caption=prompt,
                    output_path=out_path,
                    lyrics=lyrics,
                    duration=duration,
                    bpm=bpm,
                    keyscale=keyscale,
                    timesignature=timesignature,
                    seed=cfg["seed"],
                    language=language,
                    abc=abc,
                    plan_caption=cfg["plan_caption"],
                    plan_caption_prompt=cfg["plan_caption_prompt"],
                    sampler=sampler,
                    steps=steps,
                    sampling=cfg["sampling"],
                    cfg_scale=cfg_scale,
                    score=score,
                    score_semitones=score_semitones,
                    score_octaves=score_octaves,
                    concurrency=(min(2, take_count) if (take_count > 1 and not staged_flag) else 1),
                    audio_format=fmt,
                    auto_start=True,
                    save_metadata=True,
                    progress_cb=lambda m: self._update_job(job["id"], message=f"[{cfg['label']}] {m}" if take_count > 1 else m),
                    event_cb=on_event,
                    cancel_event=cancel,
                )
                sfx_dsp_info_live: dict[str, Any] | None = None
                final_dur_sec = res.duration_seconds
                if creation_mode == "sfx":
                    sfx_dsp_info_live = process_sfx_audio(
                        res.output_path,
                        trim_silence=bool(sfx_post.get("trim_silence", True)),
                        fade_edges=bool(sfx_post.get("fade_edges", True)),
                        normalize=bool(sfx_post.get("normalize", True)),
                    )
                    if sfx_dsp_info_live.get("processed") and sfx_dsp_info_live.get("final_duration"):
                        final_dur_sec = float(sfx_dsp_info_live["final_duration"])
                return {
                    "id": track_id,
                    "batch_id": batch_id,
                    "take_index": cfg["idx"],
                    "take_count": take_count,
                    "take_label": cfg["label"],
                    "take_variant": cfg["variant"],
                    "take_strategy": take_strategy,
                    "creation_mode": creation_mode,
                    "sfx_dsp": sfx_dsp_info_live,
                    "user_direction": user_direction,
                    "session_id": res.session_id,
                    "title": take_title,
                    "base_title": title,
                    "prompt": prompt,
                    "lyrics": lyrics,
                    "instrumental": True if creation_mode == "sfx" else (not bool(lyrics.strip()) or all(
                        ln.strip().startswith("[") and ln.strip().endswith("]")
                        for ln in lyrics.splitlines()
                        if ln.strip()
                    )),
                    "genre_key": genre_key,
                    "template_id": template_id,
                    "audio_path": str(res.output_path),
                    "filename": res.output_path.name,
                    "format": res.audio_format,
                    "duration": duration or (round(final_dur_sec, 2) if final_dur_sec else res.plan.get("duration")),
                    "duration_seconds": final_dur_sec,
                    "elapsed_seconds": round(res.elapsed_seconds, 2),
                    "bpm": res.plan.get("bpm") or bpm,
                    "keyscale": res.plan.get("keyscale") or keyscale,
                    "timesignature": res.plan.get("timesignature") or timesignature,
                    "seed": res.seed,
                    "plan": res.plan,
                    "score_abc": res.score_abc,
                    "score_path": str(res.score_path) if res.score_path else None,
                    "favorite": False,
                    "created_at": datetime.now().isoformat(timespec="seconds"),
                }

            def _run_generate() -> None:
                results: list[dict[str, Any]] = []
                try:
                    configs = [_resolve_take_config(i) for i in range(take_count)]
                    # Render takes sequentially (acemusic vLLM runs 1 song at a time on GPU).
                    # Persist each finished take immediately so Take A is playable while Take B renders
                    # and can never be lost if a later take is cancelled or fails.
                    for c in configs:
                        if cancel.is_set():
                            break
                        if take_count > 1:
                            self._update_job(
                                job["id"],
                                message=f"[{c['label']} {c['idx'] + 1}/{take_count}] Starting generation ...",
                                progress=_take_progress(c["idx"], "starting"),
                            )
                        rec = _render_single_take(c)
                        if rec is None or cancel.is_set():
                            break
                        results.append(rec)
                        with self._lock:
                            # Keep Take A at index 0, Take B at index 1, etc. within the newest batch
                            insert_pos = min(len(results) - 1, len(self.tracks))
                            self.tracks.insert(insert_pos, {**rec, "recipe": recipe} if recipe else rec)
                            self._save_tracks()

                    if cancel.is_set():
                        self._update_job(
                            job["id"],
                            status="cancelled",
                            error=None,
                            message="Cancelled",
                            result=results[0] if results else None,
                            results=results,
                            finished_at=time.time(),
                        )
                    else:
                        self._update_job(
                            job["id"],
                            status="complete",
                            message=f"Saved {len(results)} take(s): {results[0]['filename']}" if results else "Completed",
                            result=results[0] if results else None,
                            results=results,
                            finished_at=time.time(),
                        )
                except Exception as exc:
                    if cancel.is_set():
                        self._update_job(
                            job["id"],
                            status="cancelled",
                            error=None,
                            message="Cancelled",
                            result=results[0] if results else None,
                            results=results,
                            finished_at=time.time(),
                        )
                    else:
                        self._update_job(
                            job["id"],
                            status="failed",
                            error=str(exc),
                            finished_at=time.time(),
                        )

            self._start_audio_job(job, cancel, _run_generate)
            return self.state()

        if method == "style.capabilities":
            return self._get_reverse_capabilities(force=True)

        if method == "style.installTagger":
            with self._lock:
                models_dir = self.manager.paths.models_dir
            status = install_local_audio_tagger(models_dir)
            self._get_reverse_capabilities(force=True)
            return status

        if method == "style.testProvider":
            with self._lock:
                saved_provider = str(self.settings.get("style_reverse_provider") or "local-tagger").strip()
                saved_base = str(self.settings.get("style_reverse_api_base") or "").strip()
                saved_key = str(self.settings.get("style_reverse_api_key") or "").strip()
                saved_model = str(self.settings.get("style_reverse_model") or "").strip()
                saved_cli = str(self.settings.get("style_reverse_cli") or "auto").strip()
            req_provider = str(params.get("provider") or saved_provider).strip().lower()
            if req_provider == "openai-compatible":
                api_base = (
                    str(params.get("api_base") or "").strip()
                    if "api_base" in params
                    else saved_base
                )
                api_key = str(params.get("api_key") or "").strip() or saved_key
                model = (
                    str(params.get("model") or "").strip()
                    if "model" in params
                    else saved_model
                )
                timeout_raw = params.get("timeout")
                timeout_val = 10.0 if timeout_raw in (None, "") else float(timeout_raw)
                return test_openai_compatible_provider(
                    api_base=api_base,
                    api_key=api_key,
                    model=model,
                    timeout=timeout_val,
                )

            caps = self._get_reverse_capabilities(force=True)
            tagger_st = caps["tagger"]
            if req_provider in ("local-mir", "local-tagger"):
                return {
                    "ok": True,
                    "provider": "local-tagger" if req_provider == "local-tagger" else "local-mir",
                    "tagger": tagger_st,
                    "message": f"Local CPU analyzer ready ({tagger_st['provider']})",
                    "detail": tagger_st["model_path"],
                }

            cli_info = caps["cli"]
            avail = cli_info.get("available") or []
            req_cli = str(
                params.get("cli")
                or params.get("cli_id")
                or saved_cli
                or "auto"
            ).strip().lower()
            chosen = (
                (avail[0] if avail else None)
                if req_cli == "auto"
                else next((c for c in avail if c.get("id") == req_cli), None)
            )
            if chosen is not None:
                version_txt = ""
                if not self.fixture_mode:
                    try:
                        import subprocess as _sub

                        proc = _sub.run(
                            [str(chosen["binary"]), "--version"],
                            stdin=_sub.DEVNULL,
                            capture_output=True,
                            text=True,
                            encoding="utf-8",
                            errors="replace",
                            timeout=8.0,
                            **windows_no_window_kwargs(force=True),
                        )
                        out_line = (proc.stdout or proc.stderr or "").strip().splitlines()
                        if out_line:
                            version_txt = out_line[0][:80]
                    except Exception:
                        version_txt = ""
                ver_suffix = f" · {version_txt}" if version_txt else ""
                return {
                    "ok": True,
                    "provider": "local-cli" if req_provider == "local-cli" else "cli",
                    "cli": chosen["id"],
                    "binary": chosen["binary"],
                    "native_audio": bool(chosen.get("native_audio")),
                    "message": f"{chosen['label']} ready{ver_suffix}",
                    "detail": str(chosen["binary"]),
                }

            if req_provider == "auto":
                return {
                    "ok": True,
                    "provider": "local-tagger",
                    "cli": None,
                    "tagger": tagger_st,
                    "message": (
                        f"No local AI CLI detected; automatic Tier-3 CPU fallback ({tagger_st['provider']}) is ready."
                    ),
                    "detail": tagger_st["provider"],
                }
            return {
                "ok": False,
                "provider": "local-cli" if req_provider == "local-cli" else "cli",
                "cli": None,
                "message": f"Requested local AI CLI ({req_cli}) was not found on PATH.",
                "detail": "Install agy, claude, or codex, or enable local-tagger as Priority #1.",
            }

        if method == "style.reverse":
            raw_path = str(params.get("audio_path") or "").strip()
            audio_path = Path(raw_path).expanduser().resolve() if raw_path else None
            if audio_path is None or not audio_path.is_file():
                raise ValueError("Reference audio file not found")

            from .style_reverse import analyze_reference_audio

            use_multimodal = params.get("use_multimodal")
            raw_prov_override = params.get("provider_override")
            if raw_prov_override is None:
                raw_prov_override = params.get("providerOverride")
            provider_override = str(raw_prov_override or "").strip().lower() or None

            raw_cli_override = params.get("cli_override")
            if raw_cli_override is None:
                raw_cli_override = params.get("cliOverride")
            cli_override = str(raw_cli_override or "").strip().lower() or None

            with self._lock:
                saved_priority = normalize_reverse_priority(self.settings.get("style_reverse_priority"))
                saved_enabled = normalize_reverse_enabled(self.settings.get("style_reverse_enabled"))
                saved_cli = str(self.settings.get("style_reverse_cli") or "auto").strip().lower()
                api_base = str(self.settings.get("style_reverse_api_base") or "").strip()
                api_key = str(self.settings.get("style_reverse_api_key") or "").strip()
                model = str(self.settings.get("style_reverse_model") or "").strip()
                models_dir = self.manager.paths.models_dir

            effective_cli = cli_override or saved_cli or "auto"
            eff_priority = list(saved_priority)
            eff_enabled = dict(saved_enabled)

            if provider_override == "openai-compatible" or (provider_override is None and use_multimodal is True):
                eff_priority = normalize_reverse_priority(["openai-compatible", *saved_priority])
                eff_enabled["openai-compatible"] = True
            elif provider_override in ("cli", "local-cli"):
                eff_priority = normalize_reverse_priority(["local-cli", *saved_priority])
                eff_enabled["local-cli"] = True
            elif provider_override in ("local-mir", "local-tagger") or (
                provider_override is None and use_multimodal is False
            ):
                eff_priority = normalize_reverse_priority(["local-tagger", *saved_priority])
                eff_enabled["local-tagger"] = True

            if self.fixture_mode:
                eff_enabled["local-cli"] = False

            pipeline_config: dict[str, Any] = {
                "priority": eff_priority,
                "enabled": eff_enabled,
                "cli_id": effective_cli,
                "multimodal_config": {
                    "enabled": True,
                    "provider": "openai-compatible",
                    "api_base": api_base,
                    "api_key": api_key,
                    "model": model,
                },
            }

            return analyze_reference_audio(
                audio_path,
                pipeline_config=pipeline_config,
                models_dir=models_dir,
            )

        if method == "style.buildVariation":
            from .style_reverse import build_reverse_variation_recipe

            reverse_result = params.get("reverse_result")
            if not isinstance(reverse_result, dict):
                raise ValueError("style.buildVariation requires a reverse_result object")
            variation_mode = str(params.get("variation_mode") or "faithful").strip()
            raw_selected = params.get("selected_instruments")
            selected_instruments = (
                [str(x).strip() for x in raw_selected if str(x).strip()]
                if isinstance(raw_selected, list)
                else None
            )
            blueprint_id = str(params.get("blueprint_id") or "").strip() or None
            target_ensemble_id = str(params.get("target_ensemble_id") or "").strip() or None
            bridge_solo = str(params.get("bridge_solo") or "").strip() or None
            macro_id = str(params.get("macro_id") or "").strip() or None
            return build_reverse_variation_recipe(
                reverse_result,
                variation_mode=variation_mode,
                selected_instruments=selected_instruments,
                blueprint_id=blueprint_id,
                target_ensemble_id=target_ensemble_id,
                bridge_solo=bridge_solo,
                macro_id=macro_id,
            )

        if method == "cover.status":
            folder_supplied = "folder" in params and params.get("folder") is not None
            folder = str(params.get("folder") or "").strip() if folder_supplied else ""
            with self._lock:
                configured = str(self.settings.get("sheetsage2_dir") or "").strip()

            if folder_supplied and folder == "":
                with self._lock:
                    self.settings["sheetsage2_dir"] = ""
                    self._save_settings()
                configured = ""

            if self.fixture_mode:
                if folder:
                    with self._lock:
                        self.settings["sheetsage2_dir"] = folder
                        self._save_settings()
                    configured = folder
                return {
                    "available": True,
                    "configured_dir": configured or "fixture://sheetsage2",
                    "message": "SheetSage2 fixture mode ready",
                }

            res = self.manager.sheetsage2_status(folder or configured or None)
            if folder and res.get("available"):
                with self._lock:
                    self.settings["sheetsage2_dir"] = folder
                    self._save_settings()
            return res

        if method == "cover.transcribe":
            raw_path = str(params.get("audio_path") or "").strip()
            audio_path = Path(raw_path).expanduser().resolve() if raw_path else None
            if audio_path is None or not audio_path.is_file():
                raise ValueError("Reference audio file not found")
            if self.fixture_mode:
                return {
                    "session_id": f"fixture-cover-{uuid.uuid4().hex[:8]}",
                    "abc": "X:1\nT:Transcribed Reference\nM:4/4\nL:1/8\nQ:1/4=120\nK:C\nC2 E2 G2 c2 | B2 G2 E2 C2 | D2 F2 A2 d2 | G4 C4 |]\n",
                    "seconds": 0.4,
                    "source": "sheetsage2-fixture",
                    "filename": audio_path.name,
                }
            return self.manager.transcribe_audio_to_abc(audio_path)

        if method == "track.retake":
            track_id = str(params.get("track_id") or "").strip()
            if not track_id:
                raise AceMusicError("track_id is required for track.retake")

            raw_abc_prefix = params.get("abc_prefix")
            abc_prefix_raw = str(raw_abc_prefix) if isinstance(raw_abc_prefix, str) else ""
            is_abc_retake = bool(abc_prefix_raw.strip())
            abc_prefix_norm = abc_prefix_raw.replace("\r\n", "\n").replace("\r", "\n") if is_abc_retake else ""

            at_seconds_raw = params.get("at_seconds")
            if is_abc_retake:
                if at_seconds_raw in (None, ""):
                    at_seconds = 0.0
                else:
                    at_seconds = float(at_seconds_raw)
                    if not math.isfinite(at_seconds) or at_seconds < 0.0:
                        raise ValueError(f"Retake position must be a finite number >= 0, got {at_seconds_raw!r}")
            else:
                if at_seconds_raw in (None, ""):
                    raise ValueError("at_seconds is required for track.retake")
                at_seconds = float(at_seconds_raw)
                if not math.isfinite(at_seconds):
                    raise ValueError(f"Retake position must be a finite number, got {at_seconds_raw!r}")

            with self._lock:
                parent = next((dict(t) for t in self.tracks if t.get("id") == track_id), None)
            if parent is None:
                raise AceMusicError(f"Track not found: {track_id}")
            parent_session_id = str(parent.get("session_id") or "").strip()
            if not self.fixture_mode and not parent_session_id:
                raise AceMusicError(
                    "Parent track does not have a session_id; retake is only supported for tracks generated by the local engine."
                )

            if is_abc_retake:
                parent_score = parent.get("score_abc")
                if not isinstance(parent_score, str) or not parent_score.strip():
                    raise AceMusicError(
                        "Parent track does not have an ABC score; abc_prefix retake requires a track with score_abc."
                    )
                parent_score_norm = parent_score.replace("\r\n", "\n").replace("\r", "\n")
                if not parent_score_norm.startswith(abc_prefix_norm):
                    raise AceMusicError(
                        "abc_prefix must be an exact prefix of the parent track's score_abc."
                    )
                ends_at_boundary = abc_prefix_norm.rstrip().endswith(("|", "]", ":")) or bool(
                    re.search(r"^K:[^\n]*\n\s*\Z", abc_prefix_norm, re.M)
                )
                if not ends_at_boundary:
                    raise AceMusicError(
                        "abc_prefix must end at a complete barline or K: header boundary."
                    )

            parent_duration = 0.0
            dur_sec_raw = parent.get("duration_seconds")
            if dur_sec_raw not in (None, ""):
                try:
                    cand = float(dur_sec_raw)
                    if math.isfinite(cand) and cand > 0:
                        parent_duration = cand
                except (TypeError, ValueError):
                    pass
            if parent_duration <= 0:
                dur_fallback = parent.get("duration")
                if dur_fallback not in (None, ""):
                    try:
                        cand = float(dur_fallback)
                        if math.isfinite(cand) and cand > 0:
                            parent_duration = cand
                    except (TypeError, ValueError):
                        pass

            if not is_abc_retake:
                if 0 < parent_duration <= 2.0:
                    raise ValueError("Track is too short to retake (must be > 2.0s)")
                if at_seconds < 1.0:
                    raise ValueError("Retake position must be at least 1.0 second")
                if parent_duration > 2.0 and at_seconds >= parent_duration - 1.0:
                    raise ValueError(
                        f"Retake position ({at_seconds:.1f}s) must be less than track duration minus 1s ({parent_duration - 1.0:.1f}s)"
                    )

            base_seed = int(params["seed"]) if params.get("seed") not in (None, "") else None
            take_count_raw = params.get("take_count")
            take_count = int(take_count_raw) if take_count_raw not in (None, "") else 1
            take_count = max(1, min(2, take_count))
            fmt = str(params.get("format") or ("wav" if self.fixture_mode else "mp3")).lower()
            if self.fixture_mode:
                fmt = "wav"
            if fmt not in ("mp3", "flac", "wav"):
                fmt = "wav" if self.fixture_mode else "mp3"

            raw_parent_title = str(parent.get("base_title") or parent.get("title") or "Track").strip()
            parent_title = (
                re.sub(
                    r"(?:\s*(?:·\s*Take\s+[A-Z0-9]+|\(Retake\s+@[^)]+\)|\(Score\s+Retake\)))+$",
                    "",
                    raw_parent_title,
                ).strip()
                or "Track"
            )
            mmss = _fmt_mmss(at_seconds)
            if is_abc_retake and at_seconds <= 0.0:
                base_retake_title = f"{parent_title} (Score Retake)"
            else:
                base_retake_title = f"{parent_title} (Retake @{mmss})"
            batch_id = uuid.uuid4().hex[:12]
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            labels = ["Take A", "Take B"]
            job_label = f"{base_retake_title} (×{take_count})" if take_count > 1 else base_retake_title
            job, cancel = self._create_job(
                "retake",
                job_label,
                {
                    "batch_id": batch_id,
                    "parent_track_id": parent["id"],
                    "retake_at_seconds": round(float(at_seconds), 2),
                    "take_count": take_count,
                },
            )

            def _res_get(obj: Any, key: str, default: Any = None) -> Any:
                if isinstance(obj, dict):
                    return obj.get(key, default)
                return getattr(obj, key, default)

            def _render_retake_take(idx: int) -> dict[str, Any] | None:
                t0 = time.monotonic()
                new_track_id = uuid.uuid4().hex[:12]
                take_label = labels[idx] if idx < len(labels) else f"Take {idx + 1}"
                if base_seed is not None and base_seed >= 0:
                    take_seed = base_seed if idx == 0 else (base_seed + 101 * idx)
                else:
                    take_seed = secrets.randbits(31)

                suffix = f"_take{chr(65 + idx)}" if take_count > 1 else ""
                filename = f"{ts}_{_slugify(parent_title)}_retake{suffix}_{new_track_id[:6]}.{fmt}"
                out_path = self.manager.paths.tracks_dir / filename
                take_title = base_retake_title if take_count == 1 else f"{base_retake_title} · {take_label}"
                target_dur = parent_duration or float(parent.get("duration") or 60.0)

                if self.fixture_mode:
                    self._update_job(
                        job["id"],
                        message=f"Retaking {take_label} ({idx + 1}/{take_count}) from {mmss} ...",
                        progress=_job_progress("render", at_seconds, target_dur, take=idx + 1),
                    )
                    time.sleep(0.2)
                    if cancel.is_set():
                        return None
                    parent_audio = Path(str(parent.get("audio_path") or ""))
                    fixture_cut = (
                        at_seconds
                        if at_seconds >= 0.5
                        else min(2.0, max(0.5, parent_duration / 2.0 if parent_duration > 0 else 1.0))
                    )
                    actual_dur = _generate_fixture_retake_wav(
                        parent_audio,
                        out_path,
                        at_seconds=fixture_cut,
                        bpm=int(parent.get("bpm") or 108),
                        variant=idx,
                        seed=take_seed,
                    )
                    elapsed = time.monotonic() - t0
                    fixture_rec: dict[str, Any] = {
                        "id": new_track_id,
                        "batch_id": batch_id,
                        "take_index": idx,
                        "take_count": take_count,
                        "take_label": take_label,
                        "take_variant": "retake",
                        "take_strategy": "retake",
                        "creation_mode": parent.get("creation_mode") or "instrumental",
                        "user_direction": parent.get("user_direction") or "",
                        "parent_track_id": parent["id"],
                        "retake_at_seconds": round(float(at_seconds), 2),
                        "session_id": f"fixture-retake-{uuid.uuid4().hex[:8]}",
                        "title": take_title,
                        "base_title": base_retake_title,
                        "prompt": parent.get("prompt") or "",
                        "lyrics": parent.get("lyrics") or "",
                        "instrumental": bool(parent.get("instrumental", True)),
                        "genre_key": parent.get("genre_key") or "custom",
                        "template_id": parent.get("template_id"),
                        "audio_path": str(out_path),
                        "filename": out_path.name,
                        "format": "wav",
                        "duration": parent.get("duration") or round(actual_dur, 2),
                        "duration_seconds": round(actual_dur, 2),
                        "elapsed_seconds": round(elapsed, 2),
                        "bpm": parent.get("bpm") or 108,
                        "keyscale": parent.get("keyscale") or "C major",
                        "timesignature": parent.get("timesignature") or 4,
                        "seed": take_seed,
                        "plan": parent.get("plan") or {},
                        "score_abc": parent.get("score_abc"),
                        "score_path": None,
                        "favorite": False,
                        "created_at": datetime.now().isoformat(timespec="seconds"),
                    }
                    if is_abc_retake:
                        fixture_rec["retake_mode"] = "abc_prefix"
                    return fixture_rec

                def _on_retake_progress(ev: Any) -> None:
                    prefix = f"[{take_label} {idx + 1}/{take_count}] " if take_count > 1 else ""
                    if isinstance(ev, dict):
                        stage = ev.get("stage")
                        if stage == "plan" and isinstance(ev.get("plan"), dict):
                            self._update_job(job["id"], plan=ev["plan"], message=f"{prefix}Retake plan ready, rendering audio ...")
                        elif stage == "audio":
                            rendered = float(ev.get("rendered_seconds") or 0.0)
                            tgt = float(ev.get("target_seconds") or target_dur)
                            self._update_job(
                                job["id"],
                                progress=_job_progress("render", rendered, tgt, take=idx + 1),
                                message=f"{prefix}Retaking audio {rendered:.1f}s / {tgt:.0f}s ...",
                            )
                        elif ev.get("message"):
                            self._update_job(job["id"], message=f"{prefix}{ev['message']}")
                    elif ev is not None:
                        self._update_job(job["id"], message=f"{prefix}{ev}")

                def _on_retake_event(ev: dict[str, Any]) -> None:
                    stage = ev.get("stage")
                    prefix = f"[{take_label} {idx + 1}/{take_count}] " if take_count > 1 else ""
                    if stage == "queued":
                        self._update_job(
                            job["id"],
                            progress=_job_progress("queued", take=idx + 1),
                            message=f"{prefix}Waiting for GPU queue ...",
                        )
                    elif stage in ("planning", "score", "render"):
                        # A retake keeps the score it has, so "score" only shows when the engine writes one.
                        self._update_job(
                            job["id"],
                            progress=_job_progress(
                                stage, at_seconds, target_dur, take=idx + 1, writes_score=stage == "score", bars=ev.get("bars")
                            ),
                        )
                    elif stage == "plan" and isinstance(ev.get("plan"), dict):
                        self._update_job(job["id"], plan=ev["plan"], message=f"{prefix}Retake plan ready, rendering audio ...")
                    elif stage == "audio":
                        rendered = float(ev.get("rendered_seconds") or 0.0)
                        tgt = float(ev.get("target_seconds") or target_dur)
                        self._update_job(
                            job["id"],
                            progress=_job_progress("render", rendered, tgt, take=idx + 1),
                            message=f"{prefix}Retaking audio {rendered:.1f}s / {tgt:.0f}s ...",
                        )

                extra_meta: dict[str, Any] = {
                    "parent_track_id": parent["id"],
                    "retake_at_seconds": round(float(at_seconds), 2),
                    "title": take_title,
                    "take_label": take_label,
                }
                if is_abc_retake:
                    extra_meta["retake_mode"] = "abc_prefix"
                retake_kwargs: dict[str, Any] = {
                    "cut_seconds": at_seconds,
                    "output_path": out_path,
                    "seed": take_seed,
                    "audio_format": fmt,
                    "target_duration": target_dur,
                    "progress_callback": _on_retake_progress,
                    "event_cb": _on_retake_event,
                    "cancel_event": cancel,
                    "extra_meta": extra_meta,
                }
                if is_abc_retake:
                    retake_kwargs["abc_prefix"] = abc_prefix_norm
                res = self.manager.retake_session(parent_session_id, **retake_kwargs)
                elapsed = time.monotonic() - t0
                res_output_path = Path(str(_res_get(res, "output_path", out_path)))
                res_plan = _res_get(res, "plan") or parent.get("plan") or {}
                res_dur = _res_get(res, "duration_seconds")
                res_elapsed = _res_get(res, "elapsed_seconds")
                res_score_path = _res_get(res, "score_path")
                live_rec: dict[str, Any] = {
                    "id": new_track_id,
                    "batch_id": batch_id,
                    "take_index": idx,
                    "take_count": take_count,
                    "take_label": take_label,
                    "take_variant": "retake",
                    "take_strategy": "retake",
                    "creation_mode": parent.get("creation_mode") or "instrumental",
                    "user_direction": parent.get("user_direction") or "",
                    "parent_track_id": parent["id"],
                    "retake_at_seconds": round(float(at_seconds), 2),
                    "session_id": _res_get(res, "session_id") or parent.get("session_id"),
                    "title": take_title,
                    "base_title": base_retake_title,
                    "prompt": parent.get("prompt") or "",
                    "lyrics": parent.get("lyrics") or "",
                    "instrumental": bool(parent.get("instrumental", True)),
                    "genre_key": parent.get("genre_key") or "custom",
                    "template_id": parent.get("template_id"),
                    "audio_path": str(res_output_path),
                    "filename": res_output_path.name,
                    "format": str(_res_get(res, "audio_format") or fmt),
                    "duration": parent.get("duration") or (round(float(res_dur), 2) if res_dur else res_plan.get("duration")),
                    "duration_seconds": round(float(res_dur), 2) if res_dur is not None else parent.get("duration_seconds"),
                    "elapsed_seconds": round(float(res_elapsed if res_elapsed is not None else elapsed), 2),
                    "bpm": res_plan.get("bpm") or parent.get("bpm"),
                    "keyscale": res_plan.get("keyscale") or parent.get("keyscale"),
                    "timesignature": res_plan.get("timesignature") or parent.get("timesignature") or 4,
                    "seed": _res_get(res, "seed") if _res_get(res, "seed") is not None else take_seed,
                    "plan": res_plan,
                    "score_abc": _res_get(res, "score_abc") if _res_get(res, "score_abc") is not None else parent.get("score_abc"),
                    "score_path": str(res_score_path) if res_score_path else None,
                    "favorite": False,
                    "created_at": datetime.now().isoformat(timespec="seconds"),
                }
                if is_abc_retake:
                    live_rec["retake_mode"] = "abc_prefix"
                return live_rec

            recipe = parent.get("recipe")

            def _run_retake() -> None:
                results: list[dict[str, Any]] = []
                try:
                    for idx in range(take_count):
                        if cancel.is_set():
                            break
                        if take_count > 1:
                            take_label = labels[idx] if idx < len(labels) else f"Take {idx + 1}"
                            self._update_job(
                                job["id"],
                                message=f"[{take_label} {idx + 1}/{take_count}] Starting retake from {mmss} ...",
                                progress=_job_progress(
                                    "starting",
                                    at_seconds,
                                    parent_duration or float(parent.get("duration") or 60.0),
                                    take=idx + 1,
                                ),
                            )
                        rec = _render_retake_take(idx)
                        if rec is None or cancel.is_set():
                            break
                        results.append(rec)
                        with self._lock:
                            insert_pos = min(len(results) - 1, len(self.tracks))
                            self.tracks.insert(insert_pos, {**rec, "recipe": recipe} if recipe else rec)
                            self._save_tracks()

                    if cancel.is_set():
                        self._update_job(
                            job["id"],
                            status="cancelled",
                            error=None,
                            message="Cancelled",
                            result=results[0] if results else None,
                            results=results,
                            finished_at=time.time(),
                        )
                    else:
                        self._update_job(
                            job["id"],
                            status="complete",
                            message=f"Saved {len(results)} retake(s): {results[0]['filename']}" if results else "Completed",
                            result=results[0] if results else None,
                            results=results,
                            finished_at=time.time(),
                        )
                except Exception as exc:
                    if cancel.is_set():
                        self._update_job(
                            job["id"],
                            status="cancelled",
                            error=None,
                            message="Cancelled",
                            result=results[0] if results else None,
                            results=results,
                            finished_at=time.time(),
                        )
                    else:
                        self._update_job(
                            job["id"],
                            status="failed",
                            error=str(exc),
                            finished_at=time.time(),
                        )

            self._start_audio_job(job, cancel, _run_retake)
            return {"job_id": job["id"]}

        if method == "track.recipe":
            tid = str(params.get("id") or "")
            with self._lock:
                track = next((t for t in self.tracks if t.get("id") == tid), None)
                if track is None:
                    raise AceMusicError(f"Track not found: {tid}")
                return {"id": tid, "recipe": track.get("recipe")}

        if method == "track.favorite":
            tid = str(params.get("id") or "")
            with self._lock:
                for tr in self.tracks:
                    if tr["id"] == tid:
                        tr["favorite"] = not bool(tr.get("favorite"))
                        self._save_tracks()
                        break
            return self.state()

        if method == "track.rename":
            tid = str(params.get("id") or "")
            new_title = str(params.get("title") or "").strip()[:120]
            if new_title:
                with self._lock:
                    for tr in self.tracks:
                        if tr["id"] == tid:
                            tr["title"] = new_title
                            self._save_tracks()
                            break
            return self.state()

        if method == "track.favoriteMany":
            ids = _track_ids(params)
            with self._lock:
                for tr in self.tracks:
                    if tr["id"] in ids:
                        tr["favorite"] = bool(params.get("favorite"))
                self._save_tracks()
            return self.state()

        if method == "track.exportMany":
            ids = _track_ids(params)
            raw_dir = str(params.get("dest_dir") or "").strip()
            if not raw_dir or not Path(raw_dir).expanduser().is_dir():
                raise AceMusicError(f"Export folder not found: {raw_dir}")
            dest_dir = Path(raw_dir).expanduser().resolve()
            with self._lock:
                sources = [(str(tr.get("title") or ""), Path(tr["audio_path"])) for tr in self.tracks if tr["id"] in ids]
            failed: list[str] = []
            for title, source in sources:
                # Never over a file that is already there.
                dest, n = dest_dir / source.name, 2
                while dest.exists():
                    dest, n = dest_dir / f"{source.stem} ({n}){source.suffix}", n + 1
                try:
                    shutil.copy2(source, dest)
                except OSError as exc:
                    print(f"[export] {source}: {exc}", file=sys.stderr, flush=True)
                    dest.unlink(missing_ok=True)
                    failed.append(title or source.name)
            return {"exported": len(sources) - len(failed), "dest_dir": str(dest_dir), "failed": failed}

        if method in ("track.delete", "track.deleteMany"):
            ids = _track_ids(params) if method == "track.deleteMany" else {str(params.get("id") or "")}
            with self._lock:
                kept = []
                not_deleted: list[str] = []
                for tr in self.tracks:
                    if tr["id"] not in ids:
                        kept.append(tr)
                        continue
                    audio = Path(tr["audio_path"]) if tr.get("audio_path") else None
                    try:
                        if audio:
                            audio.unlink(missing_ok=True)
                    except OSError as exc:  # On Windows, a file that is open elsewhere.
                        print(f"[delete] {audio}: {exc}", file=sys.stderr, flush=True)
                        not_deleted.append(str(tr.get("title") or audio))
                        kept.append(tr)
                        continue
                    beside = [Path(tr["score_path"])] if tr.get("score_path") else []
                    if audio:
                        beside.append(audio.with_suffix(".meta.json"))
                    for extra in beside:
                        try:
                            extra.unlink(missing_ok=True)
                        except OSError as exc:
                            print(f"[delete] {extra}: {exc}", file=sys.stderr, flush=True)
                self.tracks = kept
                self._save_tracks()
            if not_deleted and method == "track.delete":
                raise AceMusicError(f"Could not delete the file of {not_deleted[0]}; it may be in use")
            return {**self.state(), "failed": not_deleted}

        if method == "track.export":
            source_path = Path(str(params.get("source_path") or "")).expanduser().resolve()
            dest_path = Path(str(params.get("dest_path") or "")).expanduser().resolve()
            if not source_path.is_file():
                raise AceMusicError(f"Source audio not found: {source_path}")
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_path, dest_path)
            return {"exported_path": str(dest_path)}

        if method == "job.cancel":
            jid = str(params.get("job_id") or "")
            with self._lock:
                ev = self._cancel_events.get(jid)
                if ev:
                    ev.set()
                self._audio_turn.notify_all()
            return self.state()

        raise AceMusicError(f"Unknown RPC method: {method}")


def main(argv: list[str] | None = None) -> int:
    # Ensure UTF-8 stdio on Windows pipes/shells (prevents cp1252 issues with non-ASCII paths/text)
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass

    parser = argparse.ArgumentParser(description="Tape Deck Desktop JSON-RPC Worker")
    parser.add_argument("--home", type=Path, required=True)
    parser.add_argument("--showcase", type=Path, default=None)
    parser.add_argument("--owned-process-tree", action="store_true")
    args = parser.parse_args(argv)
    # desktop/main.cjs may have just moved ~/.ace-music-studio to ~/.tape-deck; update the paths
    # inside it (only when that default folder is the home, as the CLI does).
    finish_move(Path(args.home), Path.home())

    # Suppress Windows console popups for child subprocesses (acemusic.exe, uv.exe, ffmpeg.exe)
    # spawned by the Electron desktop worker.
    os.environ.setdefault("TAPE_DECK_GUI_WORKER", "1")

    # Dedicate original FD 1 exclusively to JSON-RPC responses and redirect FD 1 -> stderr
    # so child subprocesses (acemusic, uv, etc.) can never corrupt the Electron JSON-RPC stream.
    rpc_fd = os.dup(1)
    os.dup2(2, 1)
    rpc_out = os.fdopen(rpc_fd, "w", encoding="utf-8", buffering=1)
    rpc_out_lock = threading.Lock()
    rpc_closed = False

    def emit(payload: dict[str, Any]) -> None:
        encoded = json.dumps(payload, ensure_ascii=False) + "\n"
        with rpc_out_lock:
            if rpc_closed:
                return
            try:
                rpc_out.write(encoded)
                rpc_out.flush()
            except (ValueError, OSError):
                pass

    fixture_mode = os.environ.get("TAPE_DECK_TEST_MODE", "").lower() == "fixture"
    worker = StudioWorker(
        home_dir=args.home,
        bundled_showcase_dir=args.showcase,
        fixture_mode=fixture_mode,
    )
    atexit.register(worker.shutdown)

    signal_received = False

    def _on_signal(_signum: int, _frame: Any) -> None:
        nonlocal signal_received
        if signal_received:
            return
        signal_received = True
        # Unwind cleanly into `finally: worker.shutdown()` in normal frame context
        # instead of doing blocking I/O or subprocess calls inside a signal handler.
        raise SystemExit(0)

    for sig_name in ("SIGTERM", "SIGINT", "SIGBREAK"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            try:
                signal.signal(sig, _on_signal)
            except Exception:
                pass

    async_rpc_methods = frozenset({
        "track.exportMany",
        "style.reverse",
        "style.installTagger",
        "style.testProvider",
        "cover.status",
        "cover.transcribe",
    })

    try:
        for raw_line in sys.stdin:
            line = raw_line.strip()
            if not line:
                continue
            req_id = None
            try:
                msg = json.loads(line)
                req_id = msg.get("id")
                method = msg.get("method")
                params = msg.get("params") or {}
                if method == "shutdown":
                    worker.shutdown()
                    emit({"id": req_id, "result": {"ok": True}})
                    break
                if method in async_rpc_methods:
                    def _dispatch_async(
                        _rid: Any = req_id,
                        _method: Any = method,
                        _params: dict[str, Any] = params,
                    ) -> None:
                        try:
                            res = worker.handle(_method, _params)
                            emit({"id": _rid, "result": res})
                        except Exception as exc:
                            emit({"id": _rid, "error": str(exc)})

                    threading.Thread(
                        target=_dispatch_async,
                        name=f"rpc-{method}",
                        daemon=True,
                    ).start()
                    continue
                result = worker.handle(method, params)
                emit({"id": req_id, "result": result})
            except Exception as exc:
                emit({"id": req_id, "error": str(exc)})
    finally:
        try:
            worker.shutdown()
        finally:
            with rpc_out_lock:
                rpc_closed = True
                try:
                    rpc_out.close()
                except Exception:
                    pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
