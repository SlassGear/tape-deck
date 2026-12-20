"""Persistent JSON-RPC worker for ACE Music Studio Electron desktop app."""

from __future__ import annotations

import argparse
import atexit
import concurrent.futures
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
from typing import Any

from .catalog import TemplateLibrary
from .client import AceMusicError, AceMusicManager, ProjectPaths
from .constants import APP_VERSION, UPDATE_SCHEMA, UPDATE_URL
from .knowledge import get_knowledge_payload
from .musician import (
    compile_modular_composition,
    compile_musician_recipe,
    get_musician_catalog,
)
from .sfx import process_sfx_audio


def _slugify(text: str, max_len: int = 36) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    return (slug[:max_len].strip("-") or "track")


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
        self.update_info: dict[str, Any] | None = None

        self.manager = self._build_manager()
        online_enabled = self.settings.get("online_library_enabled", True) and not fixture_mode
        custom_origin = os.environ.get("ACE_MUSIC_LIBRARY_ORIGIN") or self.settings.get("library_origin")
        self.library = TemplateLibrary(
            home_dir=self.home_dir,
            bundled_dir=self.bundled_showcase_dir,
            origin=custom_origin or None,
            enabled=bool(online_enabled or bool(os.environ.get("ACE_MUSIC_LIBRARY_ORIGIN"))),
        )
        # Background non-blocking refresh of online library & update notice
        if self.library.enabled:
            self.library.refresh_async(force=False)
        if not fixture_mode and self.settings.get("check_updates", True):
            threading.Thread(target=self._check_updates, daemon=True).start()
        # Auto-start local GPU service alongside desktop app (unless an external service is
        # already running, local models are not deployed yet, or disabled via env var).
        if not fixture_mode and os.environ.get("ACE_MUSIC_NO_AUTOSTART", "").lower() not in ("1", "true", "yes"):
            threading.Thread(target=self._auto_start_service_on_launch, name="ace-service-autostart", daemon=True).start()

    def _rebuild_manager(self) -> None:
        old_mgr = getattr(self, "manager", None)
        new_mgr = self._build_manager()
        if old_mgr is not None:
            new_mgr._owns_service = old_mgr.owns_service
            new_mgr._external_service_detected = old_mgr.external_service_detected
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
        }
        if self.settings_file.is_file():
            try:
                saved = json.loads(self.settings_file.read_text(encoding="utf-8"))
                if isinstance(saved, dict):
                    defaults.update(saved)
            except Exception:
                pass
        return defaults

    def _save_settings(self) -> None:
        tmp = self.settings_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.settings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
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
        custom_models = self.settings.get("models_dir") or ""
        models_path = Path(custom_models).expanduser().resolve() if custom_models else None
        paths = ProjectPaths.discover(root=self.home_dir, models_dir=models_path)
        return AceMusicManager(paths=paths, port=int(self.settings.get("port") or 23765))

    def _check_updates(self) -> None:
        try:
            req = urllib.request.Request(UPDATE_URL, headers={"User-Agent": f"ACE-Music-Studio/{APP_VERSION}"})
            with urllib.request.urlopen(req, timeout=8.0) as resp:
                data = json.loads(resp.read(65536).decode("utf-8"))
            if data.get("schema") == UPDATE_SCHEMA and isinstance(data.get("version"), str):
                if data["version"] != APP_VERSION:
                    with self._lock:
                        self.update_info = {
                            "version": data["version"],
                            "notes": str(data.get("notes", "")),
                            "url": f"{self.library.origin}/downloads/#ace-music-studio",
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
            "progress": {"rendered_seconds": 0.0, "target_seconds": 0.0, "stage": "starting"},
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
            self.jobs = self.jobs[:30]
            self._cancel_events[jid] = cancel
        return job, cancel

    def _update_job(self, jid: str, **fields: Any) -> None:
        with self._lock:
            for job in self.jobs:
                if job["id"] == jid:
                    job.update(fields)
                    return

    def state(self) -> dict[str, Any]:
        doc = self.manager.doctor()
        if self.fixture_mode:
            doc["fixture_mode"] = True
            doc["ready_to_generate"] = True
            doc["service_readiness"] = "ready"
            doc["service_running"] = True
        else:
            doc["fixture_mode"] = False

        with self._lock:
            busy = any(j["status"] in ("running", "queued") for j in self.jobs)
            jobs_copy = [dict(j) for j in self.jobs]
            tracks_copy = [dict(t) for t in self.tracks]
            upd = dict(self.update_info) if self.update_info else None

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
            "settings": dict(self.settings),
            "jobs": jobs_copy,
            "tracks": tracks_copy,
            "library": self.library.snapshot(),
            "musician": musician_cat,
            "knowledge": get_knowledge_payload(),
            "update": upd,
        }

    def handle(self, method: str, params: dict[str, Any]) -> Any:
        if method == "state":
            return self.state()

        if method == "setup.check":
            return self.state()

        if method == "setup.set":
            for key in ("models_dir", "model_source", "pypi_mirror", "precision", "staged", "port", "online_library_enabled", "library_origin", "check_updates"):
                if key in params:
                    self.settings[key] = params[key]
            self._save_settings()
            self._rebuild_manager()
            if "library_origin" in params or "online_library_enabled" in params:
                origin = params.get("library_origin") or os.environ.get("ACE_MUSIC_LIBRARY_ORIGIN") or None
                self.library.origin = (origin or self.library.origin).rstrip("/")
                self.library.enabled = bool(self.settings.get("online_library_enabled", True))
            return self.state()

        if method == "setup.auto":
            # Auto-detect existing local installation (e.g. developer checkout or ~/.ace-music-studio)
            candidates = [
                self.home_dir / "models",
                Path.home() / ".local" / "share" / "acemusic" / "models",
                Path.home() / ".ace-music-studio" / "models",
            ]
            for cand in candidates:
                st = self.manager.detect_models_status(cand)
                if st["ready"]:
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
            if manifest.get("schema") != "ace-offline-bundle" or manifest.get("schema_version") != 1:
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

            self.settings["models_dir"] = str(models_dir)
            self._save_settings()
            self._rebuild_manager()
            return self.state()

        if method == "setup.deploy":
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

            def _render_single_take(cfg: dict[str, Any]) -> dict[str, Any]:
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
                        progress={"rendered_seconds": 0.0, "target_seconds": float(fixture_target), "stage": "audio"},
                    )
                    time.sleep(0.25)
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
                        "score_abc": "X:1\nT:Fixture\nM:4/4\nK:C\nCDEF GABC|" if (abc or score) else None,
                        "score_path": None,
                        "favorite": False,
                        "created_at": datetime.now().isoformat(timespec="seconds"),
                    }

                def on_event(ev: dict[str, Any]) -> None:
                    stage = ev.get("stage")
                    prefix = f"[{cfg['label']} {cfg['idx'] + 1}/{take_count}] " if take_count > 1 else ""
                    if stage == "queued":
                        self._update_job(job["id"], message=f"{prefix}Waiting for GPU queue ...")
                    elif stage == "plan":
                        self._update_job(job["id"], plan=ev["plan"], message=f"{prefix}Musical plan ready, rendering audio ...")
                    elif stage == "audio":
                        self._update_job(
                            job["id"],
                            progress=ev,
                            message=f"{prefix}Rendering audio {ev['rendered_seconds']:.1f}s / {ev['target_seconds']:.0f}s ...",
                        )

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
                    concurrency=(min(2, take_count) if (take_count > 1 and not self.settings.get("staged", False)) else 1),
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
                try:
                    configs = [_resolve_take_config(i) for i in range(take_count)]
                    results: list[dict[str, Any]] = []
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
                                progress={"rendered_seconds": 0.0, "target_seconds": float(duration or 60), "stage": "audio"},
                            )
                        rec = _render_single_take(c)
                        results.append(rec)
                        with self._lock:
                            # Keep Take A at index 0, Take B at index 1, etc. within the newest batch
                            insert_pos = min(len(results) - 1, len(self.tracks))
                            self.tracks.insert(insert_pos, rec)
                            self._save_tracks()

                    self._update_job(
                        job["id"],
                        status="complete",
                        message=f"Saved {len(results)} take(s): {results[0]['filename']}" if results else "Cancelled",
                        result=results[0] if results else None,
                        results=results,
                        finished_at=time.time(),
                    )
                except Exception as exc:
                    self._update_job(
                        job["id"],
                        status="failed",
                        error=str(exc),
                        finished_at=time.time(),
                    )

            threading.Thread(target=_run_generate, daemon=True).start()
            return self.state()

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

        if method == "track.delete":
            tid = str(params.get("id") or "")
            with self._lock:
                kept = []
                for tr in self.tracks:
                    if tr["id"] == tid:
                        for pkey in ("audio_path", "score_path"):
                            p = tr.get(pkey)
                            if p:
                                Path(p).unlink(missing_ok=True)
                        if tr.get("audio_path"):
                            Path(tr["audio_path"]).with_suffix(".meta.json").unlink(missing_ok=True)
                    else:
                        kept.append(tr)
                self.tracks = kept
                self._save_tracks()
            return self.state()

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
            return self.state()

        raise AceMusicError(f"Unknown RPC method: {method}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ACE Music Studio Desktop JSON-RPC Worker")
    parser.add_argument("--home", type=Path, required=True)
    parser.add_argument("--showcase", type=Path, default=None)
    parser.add_argument("--owned-process-tree", action="store_true")
    args = parser.parse_args(argv)

    # Suppress Windows console popups for child subprocesses (acemusic.exe, uv.exe, ffmpeg.exe)
    # spawned by the Electron desktop worker.
    os.environ.setdefault("ACE_MUSIC_GUI_WORKER", "1")

    # Dedicate original FD 1 exclusively to JSON-RPC responses and redirect FD 1 -> stderr
    # so child subprocesses (acemusic, uv, etc.) can never corrupt the Electron JSON-RPC stream.
    rpc_fd = os.dup(1)
    os.dup2(2, 1)
    rpc_out = os.fdopen(rpc_fd, "w", encoding="utf-8", buffering=1)

    fixture_mode = os.environ.get("ACE_MUSIC_TEST_MODE", "").lower() == "fixture"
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
                    rpc_out.write(json.dumps({"id": req_id, "result": {"ok": True}}) + "\n")
                    rpc_out.flush()
                    break
                result = worker.handle(method, params)
                rpc_out.write(json.dumps({"id": req_id, "result": result}, ensure_ascii=False) + "\n")
                rpc_out.flush()
            except Exception as exc:
                err_payload = {"id": req_id, "error": str(exc)}
                rpc_out.write(json.dumps(err_payload, ensure_ascii=False) + "\n")
                rpc_out.flush()
    finally:
        try:
            worker.shutdown()
        finally:
            try:
                rpc_out.close()
            except Exception:
                pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
