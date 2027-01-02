"""Cross-platform local deployment management and HTTP API client for ACE-Music-V1-Flash."""

from __future__ import annotations

import http.client
import json
import math
import os
import platform
import random
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from . import gpu_env, kit_store
from .constants import (
    DEFAULT_PORT,
    HF_MIRROR,
    default_studio_home,
)
from .data_folder import data_folder, need_weights
from .home_move import RUNTIME_BROKEN_FLAG, broken_venvs


ALLOWED_UPLOAD_AUDIO_EXTS = {".mp3", ".mpga", ".wav", ".flac", ".ogg", ".m4a", ".aac"}
SUPPORTED_AUDIO_FORMATS = ("mp3", "flac", "wav", "ogg")
MAX_UPLOAD_AUDIO_BYTES = 200 * 1024 * 1024


def _parse_semver(version: str | None) -> tuple[int, int, int] | None:
    if not version:
        return None
    m = re.search(r"(\d+)\.(\d+)\.(\d+)", str(version))
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def _normalize_hissyfilter(value: float | None, *, allow_zero: bool = False) -> float | None:
    if value is None:
        return None
    try:
        val = float(value)
    except (TypeError, ValueError) as exc:
        raise AceMusicError(f"Invalid hissyfilter value: {value!r}") from exc
    if not math.isfinite(val) or val < 0.0 or val > 1.0:
        raise AceMusicError(f"hissyfilter must be a finite number in 0.0..1.0, got {value!r}.")
    if val == 0.0:
        return 0.0 if allow_zero else None
    rounded = round(val, 4)
    return rounded if rounded > 0.0 else val


_WEIGHT_EXTS = frozenset({".safetensors", ".pt", ".pth", ".bin", ".onnx", ".ckpt", ".th"})
_ADDONS_CACHE_TTL_SECONDS = 5.0
_LM_DIR_TO_PRECISION: dict[str, str] = {
    "lm-int4": "int4",
    "lm-fp8": "fp8",
    "lm-mxfp8": "mxfp8",
    "lm-int8": "int8",
    "lm": "bf16",
}
# Exact downward-only fallback chains implemented inside upstream `acemusic` 0.4.1:
# `bf16` and `int8` never downgrade to `fp8`/`mxfp8`, and `fp8` never downgrades to `mxfp8`.
# When none of the entries in the target's chain is installed, `acemusic` falls back to `lm/`
# (BF16) and crashes with `FileNotFoundError: No model found in .../lm`.
_ACEMUSIC_DOWNGRADE_CHAINS: dict[str, tuple[str, ...]] = {
    "bf16": ("bf16", "int8", "int4"),
    "int8": ("int8", "int4"),
    "mxfp8": ("mxfp8", "fp8", "int4"),
    "fp8": ("fp8", "int4"),
    "int4": ("int4",),
}
# Universal checkpoints preferred over architecture-gated FP8/MXFP8 when we must pick a fallback.
_FALLBACK_PREFERENCE_ORDER: tuple[str, ...] = ("int4", "int8", "bf16", "fp8", "mxfp8")
_GPU_VENDOR_PRIORITY: dict[str, int] = {"nvidia": 0, "apple": 1, "amd": 2, "musa": 3}
# acemusic's streamed INT8/BF16 path holds both LM and Audio workers (~7.4-8.4 GiB peak),
# requiring >= 10 GB VRAM. Below 9.5 GiB (4/6/8 GB GPUs), force --staged so the workers
# run one at a time (~4.2 GiB peak) instead of crashing or spilling to shared memory.
_STREAMED_INT8_MIN_VRAM_GIB = 9.5


def _has_model_artifact(
    base: Path,
    names: tuple[str, ...],
    *,
    direct_files: tuple[str, ...] = (),
) -> bool:
    for rel in direct_files:
        if (base / rel).is_file():
            return True
    for name in names:
        cand = base / name
        if cand.is_dir():
            try:
                for child in cand.iterdir():
                    if child.is_file() and child.suffix.lower() in _WEIGHT_EXTS:
                        return True
            except OSError:
                continue
        elif cand.is_file() and cand.suffix.lower() in _WEIGHT_EXTS:
            return True
    return False


def _dir_mtime_ns(path: Path) -> int:
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return -1


def _pyproject_version(py_path: Path) -> str | None:
    """Read sibling project/pyproject.toml version for a runtime venv Python path."""
    try:
        # Layout: <runtime_dir>/<hash>/venv/bin/python -> parents[2] is <runtime_dir>/<hash>
        hash_dir = py_path.parents[2]
        pyproject = hash_dir / "project" / "pyproject.toml"
        if not pyproject.is_file():
            return None
        text = pyproject.read_text(encoding="utf-8", errors="replace")
        m = re.search(r'^\s*version\s*=\s*["\']([^"\']+)["\']', text, re.M)
        return m.group(1).strip() if m else None
    except Exception:
        return None


# What the engine calls the parts of its work -> what Tape Deck shows. It writes the music and renders
# it to audio in turns, so both are one stage here.
ENGINE_STAGES = {"plan": "planning", "abc": "score", "music": "render"}


def _count_bars(abc: str) -> int:
    """Finished bars of the voice that has most of them, in a score that may still be growing."""
    voices: dict[str, int] = {}
    voice = ""
    for line in abc.splitlines():
        field = line.strip()
        if field.startswith("V:"):
            parts = field[2:].split()
            voice = parts[0] if parts else ""
        elif field and not re.match(r"%|[A-Za-z]:", field):
            voices[voice] = voices.get(voice, 0) + field.count("|")
    return max(voices.values(), default=0)


def is_windows() -> bool:
    return sys.platform == "win32" or platform.system() == "Windows"


def binary_name() -> str:
    return "acemusic.exe" if is_windows() else "acemusic"


def _is_gui_worker_env() -> bool:
    return os.environ.get("TAPE_DECK_GUI_WORKER", "").lower() in ("1", "true", "yes")


def windows_no_window_kwargs(*, force: bool = False) -> dict[str, Any]:
    """Return subprocess kwargs that suppress console window popups on Windows."""
    if not is_windows():
        return {}
    try:
        stderr_tty = bool(sys.stderr and sys.stderr.isatty())
    except Exception:
        stderr_tty = False
    gui_mode = _is_gui_worker_env() or not stderr_tty
    if force or gui_mode:
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
    return {}


@dataclass(frozen=True)
class ProjectPaths:
    root: Path
    bin_dir: Path
    acemusic_bin: Path
    config_dir: Path
    runtime_dir: Path
    models_dir: Path
    outputs_dir: Path
    library_dir: Path
    tracks_dir: Path
    showcase_dir: Path
    review_dir: Path
    configs_dir: Path

    @classmethod
    def discover(
        cls,
        root: Path | None = None,
        *,
        models_dir: Path | None = None,
    ) -> "ProjectPaths":
        if root is None:
            env_root = os.environ.get("TAPE_DECK_HOME")
            if env_root:
                root = data_folder(Path(env_root).expanduser().resolve())
            else:
                repo_candidate = Path(__file__).resolve().parents[2]
                root = default_studio_home(repo_candidate)
        else:
            root = root.expanduser().resolve()

        resolved_models = (
            models_dir.expanduser().resolve()
            if models_dir is not None
            else (root / "models")
        )

        return cls(
            root=root,
            bin_dir=root / "bin",
            acemusic_bin=root / "bin" / binary_name(),
            config_dir=root / ".config",
            runtime_dir=root / ".runtime",
            models_dir=resolved_models,
            outputs_dir=root / "outputs",
            library_dir=root / "outputs" / "library",
            tracks_dir=root / "outputs" / "tracks",
            showcase_dir=root / "outputs" / "showcase",
            review_dir=root / "review",
            configs_dir=root / "configs",
        )

    def ensure_dirs(self) -> None:
        for path in (
            self.bin_dir,
            self.config_dir,
            self.runtime_dir,
            self.root / "models",
            self.outputs_dir,
            self.library_dir,
            self.tracks_dir,
            self.showcase_dir,
            self.review_dir,
            self.configs_dir,
        ):
            if path.is_symlink():
                continue
            path.mkdir(parents=True, exist_ok=True)


class AceMusicError(RuntimeError):
    """Raised when an ACE Music deployment or generation operation fails."""


class EngineRuns(AceMusicError):
    key = "error.engineRuns"

    def __init__(self) -> None:
        super().__init__("Stop the music engine first.")


class EngineBusy(AceMusicError):
    key = "error.engineBusy"

    def __init__(self) -> None:
        super().__init__("The music engine is being installed or started. Wait until that has ended, then try again.")


@dataclass
class GenerationResult:
    session_id: str
    output_path: Path
    audio_format: str
    elapsed_seconds: float
    duration_seconds: float | None
    seed: int | None
    caption: str
    plan: dict[str, Any] = field(default_factory=dict)
    score_abc: str | None = None
    score_path: Path | None = None
    metadata_path: Path | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "output_path": str(self.output_path),
            "audio_format": self.audio_format,
            "elapsed_seconds": round(self.elapsed_seconds, 2),
            "duration_seconds": (
                round(self.duration_seconds, 2)
                if self.duration_seconds is not None
                else None
            ),
            "seed": self.seed,
            "caption": self.caption,
            "plan": self.plan,
            "score_abc": self.score_abc,
            "score_path": str(self.score_path) if self.score_path else None,
            "metadata_path": str(self.metadata_path) if self.metadata_path else None,
        }


class _LocalConnection(http.client.HTTPConnection):
    """A program on this computer is connected to at once, or not there: Windows would try a closed port for 2 s."""

    def connect(self) -> None:
        patience, self.timeout = self.timeout, 0.3
        try:
            super().connect()
        finally:
            self.timeout = patience
        self.sock.settimeout(patience)  # A busy engine may still take its time to answer.


class _LocalHandler(urllib.request.HTTPHandler):
    def http_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        local = urllib.parse.urlsplit(req.full_url).hostname in ("127.0.0.1", "localhost", "::1")
        return self.do_open(_LocalConnection, req) if local else super().http_open(req)


class AceMusicManager:
    """Manages local ACE-Music-V1-Flash binary, runtime, weights, service, and API."""

    def __init__(
        self,
        paths: ProjectPaths | None = None,
        host: str | None = None,
        port: int = DEFAULT_PORT,
    ) -> None:
        self.paths = paths or ProjectPaths.discover()
        self.paths.ensure_dirs()
        self.port = port
        self._explicit_host = host or os.environ.get("ACEMUSIC_HOST")
        self._service_lock = threading.RLock()
        self._owns_service: bool = False
        self._external_service_detected: bool = False
        self._effective_staged: bool = False
        self._starting: bool = False
        self._start_done = threading.Event()
        self._start_done.set()
        self._shutdown_requested = threading.Event()
        self._start_proc: subprocess.Popen[Any] | None = None
        self._binary_version_cache: tuple[str, float, str | None] | None = None
        self._addons_cache: tuple[tuple[Any, ...], float, dict[str, Any]] | None = None

    @property
    def owns_service(self) -> bool:
        with self._service_lock:
            return self._owns_service

    @property
    def external_service_detected(self) -> bool:
        with self._service_lock:
            return self._external_service_detected

    def request_shutdown(self) -> None:
        self._shutdown_requested.set()

    def detect_binary(self) -> Path | None:
        if self.paths.acemusic_bin.is_file():
            return self.paths.acemusic_bin
        found = shutil.which(binary_name())
        if found:
            return Path(found)
        return None

    def runtime_broken(self) -> bool:
        """Whether the moved engine runtime failed to start (see home_move._check_runtime)."""
        return (self.paths.runtime_dir / RUNTIME_BROKEN_FLAG).exists()

    def binary_version(self, *, refresh: bool = False) -> str | None:
        """Return installed acemusic version string (e.g. '0.4.1'), cached by binary path + mtime."""
        bin_path = self.detect_binary()
        if bin_path is None:
            self._binary_version_cache = None
            return None
        try:
            mtime = bin_path.stat().st_mtime
        except OSError:
            mtime = -1.0
        cached = self._binary_version_cache
        if not refresh and cached is not None and cached[0] == str(bin_path) and cached[1] == mtime:
            return cached[2]

        ver: str | None = None
        try:
            kwargs: dict[str, Any] = windows_no_window_kwargs(force=True)
            proc = subprocess.run(
                [str(bin_path), "--version"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=5.0,
                check=False,
                **kwargs,
            )
            out = (proc.stdout or proc.stderr or "").strip()
            m = re.search(r"\b(\d+\.\d+\.\d+(?:[-+][a-zA-Z0-9._-]+)?)\b", out)
            if m:
                ver = m.group(1)
        except Exception:
            ver = None
        self._binary_version_cache = (str(bin_path), mtime, ver)
        return ver

    def detect_runtime_python(self) -> Path | None:
        """Return project-local inference venv Python if installed."""
        explicit = os.environ.get("ACEMUSIC_PYTHON")
        if explicit and Path(explicit).is_file():
            return Path(explicit)

        patterns = (
            ["*/venv/Scripts/python.exe", "*/venv/bin/python"]
            if is_windows()
            else ["*/venv/bin/python", "*/venv/bin/python3"]
        )
        if self.runtime_broken():
            patterns = []

        candidates: list[tuple[int, Path]] = []
        seen: set[Path] = set()
        for pat_idx, pat in enumerate(patterns):
            for cand in self.paths.runtime_dir.glob(pat):
                # Without the engine's mark the installation was stopped halfway.
                if cand.is_file() and cand not in seen and (cand.parents[2] / "ready").is_file():
                    seen.add(cand)
                    candidates.append((pat_idx, cand))

        if candidates:
            bin_ver = self.binary_version()

            def _cand_mtime(p: Path) -> float:
                try:
                    if len(p.parents) >= 3:
                        ready_file = p.parents[2] / "ready"
                        if ready_file.exists():
                            return ready_file.stat().st_mtime
                except OSError:
                    pass
                try:
                    return p.lstat().st_mtime
                except OSError:
                    return -1.0

            def _sort_key(item: tuple[int, Path]) -> tuple[int, float, int]:
                pat_idx, p = item
                ver_match = 1 if (bin_ver and _pyproject_version(p) == bin_ver) else 0
                return (ver_match, _cand_mtime(p), -pat_idx)

            candidates.sort(key=_sort_key, reverse=True)
            return candidates[0][1]

        local_venv = (
            self.paths.root / ".venv" / "Scripts" / "python.exe"
            if is_windows()
            else self.paths.root / ".venv" / "bin" / "python"
        )
        if local_venv.is_file():
            return local_venv
        return None

    def invalidate_addons_cache(self) -> None:
        """Clear cached optional-addon detection state (e.g. after upgrade or install)."""
        self._addons_cache = None

    def detect_addons_status(
        self,
        models_dir: Path | None = None,
        *,
        refresh: bool = False,
    ) -> dict[str, Any]:
        """Inspect optional v0.4.1 addons: Hissyfilter, Audio Encoder, Stems, and binary version."""
        target = (models_dir or self.paths.models_dir).expanduser().resolve()
        ae_root = target / "audio-encoder"
        audio_cpp_root = target / "audio.cpp"
        ver = self.binary_version()
        engine_env = os.environ.get("ACEMUSIC_AUDIOCPP_SERVER", "").strip()
        cache_key = (
            str(target),
            ver,
            engine_env,
            _dir_mtime_ns(target),
            _dir_mtime_ns(ae_root),
            _dir_mtime_ns(audio_cpp_root),
        )
        now = time.monotonic()
        cached = self._addons_cache
        if not refresh and cached is not None and cached[0] == cache_key and (now - cached[1]) < _ADDONS_CACHE_TTL_SECONDS:
            return dict(cached[2])

        has_hissyfilter = _has_model_artifact(
            ae_root,
            ("hissyfilter",),
            direct_files=("hissyfilter/hissyfilter.safetensors",),
        ) or _has_model_artifact(
            target,
            ("hissyfilter",),
            direct_files=("hissyfilter/hissyfilter.safetensors",),
        )
        has_latent_encoder = _has_model_artifact(
            ae_root,
            ("ms2", "latent_encoder"),
            direct_files=("ms2/ms2_latent_encoder.safetensors",),
        ) or _has_model_artifact(
            target,
            ("latent_encoder", "ms2"),
            direct_files=("ms2/ms2_latent_encoder.safetensors",),
        )
        has_tokenizer_adapter = _has_model_artifact(
            ae_root,
            ("tokenizer", "audio_tokenizer"),
            direct_files=(
                "tokenizer/flash-audiotok-lm-lora.safetensors",
                "tokenizer/flash-audiotok-lm-projector.safetensors",
            ),
        ) or _has_model_artifact(
            target,
            ("audio_tokenizer",),
        )
        has_bf16_lm = _has_model_artifact(
            target,
            ("lm",),
            direct_files=("lm/model.safetensors",),
        )
        has_audio_tokenizer = bool(
            (has_tokenizer_adapter and (has_bf16_lm or not ae_root.is_dir()))
            or (
                not ae_root.is_dir()
                and _has_model_artifact(
                    target,
                    (
                        "audio_tokenizer",
                        "lm",
                        "lm-int8",
                        "lm-int4",
                        "lm-fp8",
                        "lm-mxfp8",
                        "lm-mlx-4bit",
                        "lm-mlx-8bit",
                    ),
                    direct_files=("lm/model.safetensors",),
                )
            )
        )
        stems_status: dict[str, Any] = {
            "engine_installed": False,
            "installed_models": [],
            "catalog": [],
        }
        try:
            from .stems import get_stems_install_status

            loaded = get_stems_install_status(target)
            if isinstance(loaded, dict):
                stems_status = loaded
        except ImportError:
            pass
        except Exception:
            pass

        stems_ready = bool(
            stems_status.get("engine_installed")
            or stems_status.get("ready")
            or stems_status.get("available")
        )
        result = {
            "binary_version": ver,
            "has_hissyfilter": has_hissyfilter,
            "hissyfilter_ready": has_hissyfilter,
            "has_latent_encoder": has_latent_encoder,
            "has_audio_tokenizer": has_audio_tokenizer,
            "audio_encoder_ready": bool(has_latent_encoder and has_audio_tokenizer),
            "stems": stems_status,
            "stems_engine_ready": stems_ready,
            "installed_stem_models": list(stems_status.get("installed_models") or []),
            "stem_catalog": list(stems_status.get("catalog") or []),
        }
        self._addons_cache = (cache_key, time.monotonic(), result)
        return dict(result)

    def install_audio_encoder(
        self,
        source: str = "auto",
        progress_cb: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        """Download and configure the v0.4.1 Audio Encoder & Hissyfilter weights."""
        need_weights(self.paths.models_dir)
        args = ["setup", "--audio-encoder", "--models", str(self.paths.models_dir)]
        msg = f"Installing Audio Encoder & Hissyfilter ({source}) into {self.paths.models_dir} ..."
        if progress_cb:
            progress_cb(msg)
        else:
            print(f"[deploy] {msg}", file=sys.stderr, flush=True)
        # The engine has these from Hugging Face only, whatever --source says; the BF16 model is a part of them.
        self._from_hubs(source, lambda _name, env: self.run_native(args, extra_env=env), progress_cb, modelscope=False)
        self.invalidate_addons_cache()
        return self.detect_addons_status(refresh=True)

    def _from_hubs(
        self, source: str, fetch: Callable[[str, dict[str, str]], Any], progress_cb: Callable[[str], None] | None = None,
        *, modelscope: bool = True,
    ) -> None:
        """Try ModelScope and Hugging Face, the chosen one first. What is complete already is kept."""
        hubs: list[tuple[str, dict[str, str]]] = [("modelscope", {}), ("huggingface", {})]
        if not modelscope:
            # For these the engine brings the hashes along. For others it believes those of the site it loads from,
            # which is fine for the two publishers and not for a mirror.
            hubs = [("huggingface", {} if "HF_ENDPOINT" in os.environ else {"HF_ENDPOINT": HF_MIRROR}), ("huggingface", {})]
        if source == "huggingface":
            hubs.reverse()
        for at, (name, env) in enumerate(hubs, 1):
            try:
                fetch(name, env)
                return
            except subprocess.CalledProcessError:
                if at == len(hubs):
                    raise
                if progress_cb:
                    progress_cb(f"{env.get('HF_ENDPOINT', name)} did not work; trying the next source ...")

    def detect_models_status(self, models_dir: Path | None = None) -> dict[str, Any]:
        target = (models_dir or self.paths.models_dir).expanduser().resolve()
        lm_variants = [
            name
            for name in ("lm-int8", "lm-int4", "lm-fp8", "lm-mxfp8", "lm", "lm-mlx-4bit", "lm-mlx-8bit")
            if (target / name).is_dir() and any((target / name).glob("*.safetensors"))
        ]
        has_dit = (target / "dit").is_dir() and any((target / "dit").glob("*.safetensors"))
        has_decoder = (target / "decoder").is_dir() and any((target / "decoder").glob("*.safetensors"))
        return {
            "path": str(target),
            "exists": target.is_dir(),
            "lm_variants": lm_variants,
            "has_lm": len(lm_variants) > 0,
            "has_dit": has_dit,
            "has_decoder": has_decoder,
            "ready": len(lm_variants) > 0 and has_dit and has_decoder,
        }

    def build_env(
        self,
        extra: dict[str, str] | None = None,
        *,
        include_detected_python: bool = True,
    ) -> dict[str, str]:
        env = os.environ.copy()
        cache_dir = self.paths.root / ".cache"
        triton_cache = cache_dir / "triton"
        inductor_cache = cache_dir / "inductor"
        vllm_cache = cache_dir / "vllm"
        for d in (cache_dir, triton_cache, inductor_cache, vllm_cache):
            d.mkdir(parents=True, exist_ok=True)

        env["XDG_CONFIG_HOME"] = str(self.paths.config_dir)
        env["XDG_CACHE_HOME"] = str(cache_dir)
        env["TRITON_CACHE_DIR"] = str(triton_cache)
        env["TORCHINDUCTOR_CACHE_DIR"] = str(inductor_cache)
        env["VLLM_CACHE_ROOT"] = str(vllm_cache)
        env["ACEMUSIC_RUNTIME_DIR"] = str(self.paths.runtime_dir)
        if not is_windows() and not shutil.which("nvcc") and "VLLM_USE_FLASHINFER_SAMPLER" not in env:
            env["VLLM_USE_FLASHINFER_SAMPLER"] = "0"
        if include_detected_python and "ACEMUSIC_PYTHON" not in env:
            runtime_py = self.detect_runtime_python()
            if runtime_py is not None:
                env["ACEMUSIC_PYTHON"] = str(runtime_py)
        if "ACEMUSIC_AUDIOCPP_SERVER" not in env:
            try:
                from .stems import _resolve_engine_path

                engine_path = _resolve_engine_path()
                if engine_path is not None:
                    env["ACEMUSIC_AUDIOCPP_SERVER"] = str(engine_path)
            except Exception:
                pass
        env["PATH"] = f"{self.paths.bin_dir}{os.pathsep}{env.get('PATH', '')}"
        if self._explicit_host:
            env["ACEMUSIC_HOST"] = self._explicit_host
        if extra:
            env.update(extra)
        return env

    def _service_json_path(self) -> Path:
        return self.paths.config_dir / "acemusic" / "service.json"

    def service_log_path(self) -> Path:
        return self.paths.config_dir / "acemusic" / "service.log"

    def resolve_host(self) -> str:
        if self._explicit_host:
            return self._explicit_host.rstrip("/")
        svc_file = self._service_json_path()
        if svc_file.exists():
            try:
                data = json.loads(svc_file.read_text(encoding="utf-8"))
                host = data.get("host") or data.get("url")
                if host:
                    return str(host).rstrip("/")
                port = data.get("port")
                if port:
                    return f"http://127.0.0.1:{port}"
            except Exception:
                pass
        return f"http://127.0.0.1:{self.port}"

    def _ensure_binary(self) -> Path:
        found = self.detect_binary()
        if not found:
            raise AceMusicError(
                f"acemusic binary not found at {self.paths.acemusic_bin}. "
                "Run deploy/setup first."
            )
        return found

    def install_binary(
        self,
        force: bool = False,
        progress_cb: Callable[[str], None] | None = None,
    ) -> Path:
        """Install the pinned acemusic. A newer one that is already here stays."""
        target = self.paths.acemusic_bin
        if target.is_file() and not force:
            return target
        say = progress_cb or (lambda message: print(f"[deploy] {message}", file=sys.stderr, flush=True))
        row = kit_store.require("acemusic")
        if target.is_file():
            current, pinned = _parse_semver(self.binary_version(refresh=True)), _parse_semver(row["version"])
            if current and (current > pinned or current == pinned and "acemusic" not in kit_store.usable()):
                say(f"Keeping acemusic {self.binary_version()}")
                return target
        kit_store.install("engine", say=say)
        # A copy, because the engine may still be running from the old one when the kit cleans up.
        kit_store.place(kit_store.kit().path("acemusic") / row["checks"][0], target, copy=True, keep=False)
        self._binary_version_cache = None
        self.invalidate_addons_cache()
        say(f"Installed {target}")
        return target

    def run_native(
        self,
        args: list[str],
        *,
        capture: bool = False,
        check: bool = True,
        extra_env: dict[str, str] | None = None,
        timeout: float | None = None,
        include_detected_python: bool = True,
    ) -> subprocess.CompletedProcess[str]:
        binary = self._ensure_binary()
        cmd = [str(binary), *args]
        kwargs: dict[str, Any] = windows_no_window_kwargs(force=capture)
        if capture or _is_gui_worker_env():
            kwargs["stdin"] = subprocess.DEVNULL
        if capture:
            kwargs["encoding"] = "utf-8"
            kwargs["errors"] = "replace"
        if timeout is not None:
            kwargs["timeout"] = timeout
        return subprocess.run(
            cmd,
            env=self.build_env(extra_env, include_detected_python=include_detected_python),
            text=True,
            capture_output=capture,
            check=check,
            **kwargs,
        )

    def setup_runtime(
        self,
        with_drafter: bool = False,
        pypi_mirror: str = "default",
        repair: bool = False,
        progress_cb: Callable[[str], None] | None = None,
        cancelled: Callable[[], bool] | None = None,
    ) -> None:
        if not gpu_env.working.acquire(blocking=False):
            raise EngineBusy()
        try:
            self._setup_runtime(with_drafter, pypi_mirror, repair, progress_cb, cancelled)
        finally:
            gpu_env.working.release()

    def _setup_runtime(
        self, with_drafter: bool, pypi_mirror: str, repair: bool, progress_cb: Callable[[str], None] | None, cancelled: Callable[[], bool] | None,
    ) -> None:
        broken_flag = self.paths.runtime_dir / RUNTIME_BROKEN_FLAG
        if broken_flag.exists():
            # Moving the data folder left this environment unable to start; build it again
            # instead of letting setup accept it as already installed.
            for venv in broken_venvs(self.paths.runtime_dir):
                shutil.rmtree(venv)
        say = progress_cb or (lambda message: print(f"[deploy] {message}", file=sys.stderr, flush=True))
        say("Preparing Python + GPU runtime ...")
        found = gpu_env.prepare(self, mirror=pypi_mirror, repair=repair, say=say, cancelled=cancelled)
        if found or with_drafter:  # Otherwise the engine has just accepted what is there.
            self.run_native(
                ["setup", *(["--with-drafter"] if with_drafter else [])],
                extra_env=found,
                include_detected_python=False,
            )
        broken_flag.unlink(missing_ok=True)
        (self.paths.runtime_dir / gpu_env.REINSTALL).unlink(missing_ok=True)
        self.invalidate_addons_cache()

    def download_models(
        self,
        source: str = "huggingface",
        precision: str | None = None,
        dry_run: bool = False,
        progress_cb: Callable[[str], None] | None = None,
    ) -> None:
        need_weights(self.paths.models_dir)
        args = [
            "download",
            "--models",
            str(self.paths.models_dir),
        ]
        if precision:
            args.extend(["--precision", precision])
        if dry_run:
            args.append("--dry-run")
        msg = f"Downloading ACE-Music-V1-Flash ({source}) into {self.paths.models_dir} ..."
        if progress_cb:
            progress_cb(msg)
        else:
            print(f"[deploy] {msg}", file=sys.stderr, flush=True)
        self._from_hubs(source, lambda name, env: self.run_native([*args, "--source", name], extra_env=env), progress_cb)

    def hardware_info(self, *, extra_env: dict[str, str] | None = None) -> dict[str, Any]:
        if not self.detect_binary():
            return {
                "hardware": {
                    "os": platform.system().lower(),
                    "arch": platform.machine().lower(),
                    "gpus": [],
                },
                "recommended": None,
                "binary_missing": True,
            }
        res = self.run_native(["hardware", "--json"], capture=True, check=True, extra_env=extra_env)
        return json.loads(res.stdout)

    def _http_json(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        timeout: float = 30.0,
    ) -> dict[str, Any]:
        url = f"{self.resolve_host()}{path}"
        data = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _LocalHandler())
        try:
            with opener.open(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            try:
                detail = exc.read().decode("utf-8", errors="replace")
            finally:
                exc.close()
            raise AceMusicError(f"HTTP {exc.code} on {method} {path}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise AceMusicError(f"Cannot reach ACE Music service at {url}: {exc}") from exc

    def _http_bytes(self, path: str, timeout: float = 120.0) -> bytes:
        url = f"{self.resolve_host()}{path}"
        req = urllib.request.Request(url, method="GET")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            try:
                detail = exc.read().decode("utf-8", errors="replace")
            finally:
                exc.close()
            raise AceMusicError(f"HTTP {exc.code} on GET {path}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise AceMusicError(f"Cannot reach ACE Music service at {url}: {exc}") from exc

    def service_status(self) -> dict[str, Any]:
        host = self.resolve_host()
        try:
            ident = self._http_json("GET", "/api/identity", timeout=2.0)
            info = self._http_json("GET", "/api/info", timeout=2.0)
            launch = None
            try:
                launch = self._http_json("GET", "/api/launch", timeout=2.0)
            except AceMusicError:
                pass
            return {
                "running": True,
                "host": host,
                "identity": ident,
                "info": info,
                "launch": launch,
            }
        except AceMusicError:
            return {"running": False, "host": host}

    def doctor(self) -> dict[str, Any]:
        """Return full local deployment & service readiness snapshot."""
        bin_path = self.detect_binary()
        py_path = self.detect_runtime_python()
        models = self.detect_models_status()
        svc = self.service_status()
        hw = None
        if bin_path:
            try:
                hw = self.hardware_info()
            except Exception:
                hw = None
        readiness = (svc.get("info") or {}).get("readiness") if svc.get("running") else "stopped"
        from .audio_tagger import get_tagger_status

        return {
            "platform": platform.system().lower(),
            "arch": platform.machine().lower(),
            "home_dir": str(self.paths.root),
            "binary_path": str(bin_path) if bin_path else None,
            "binary_ready": bin_path is not None,
            "runtime_python": str(py_path) if py_path else None,
            "runtime_ready": py_path is not None,
            "runtime_issue": (
                "The engine runtime stopped working when the data folder moved; deploy it again."
                if self.runtime_broken()
                else None
            ),
            "models": models,
            "models_ready": models["ready"],
            "audio_tagger": get_tagger_status(self.paths.models_dir),
            "service_running": bool(svc.get("running")),
            "service_readiness": readiness,
            "service_host": svc.get("host"),
            "service_info": svc.get("info"),
            "service_launch": svc.get("launch"),
            "service_managed_by_app": self.owns_service,
            "service_external": bool(svc.get("running") and not self.owns_service),
            "hardware": hw,
            "service_log": str(self.service_log_path()),
            "can_start": bool(bin_path and py_path and models["ready"]),
            "ready_to_generate": bool(svc.get("running") and readiness == "ready"),
        }

    def _wait_for_ready(self, timeout: float = 300.0) -> dict[str, Any]:
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self._shutdown_requested.is_set():
                raise AceMusicError("Service startup cancelled because application is shutting down.")
            time.sleep(1.5)
            status = self.service_status()
            readiness = (status.get("info") or {}).get("readiness") if status.get("running") else None
            if status.get("running") and readiness == "ready":
                return status
            if readiness == "failed":
                raise AceMusicError(f"Service failed to warm up. Check {self.service_log_path()}")
        raise AceMusicError("Timed out waiting for ACE Music service warmup.")

    def is_staged_active(self) -> bool:
        """Whether the active or last-launched local service runs in staged mode (no LM/Audio overlap)."""
        with self._service_lock:
            return bool(self._effective_staged)

    @staticmethod
    def _select_primary_gpu_vram_gib(gpus: Any) -> float | None:
        """Pick the planning GPU's VRAM in GiB using vendor priority (nvidia > apple > amd > musa), then largest VRAM."""
        if not isinstance(gpus, list):
            return None
        candidates: list[tuple[int, float]] = []
        for gpu in gpus:
            if not isinstance(gpu, dict):
                continue
            total = gpu.get("total_bytes")
            if not isinstance(total, (int, float)) or total <= 0:
                continue
            vendor = str(gpu.get("vendor") or "").strip().lower()
            prio = _GPU_VENDOR_PRIORITY.get(vendor, len(_GPU_VENDOR_PRIORITY))
            candidates.append((prio, -float(total)))
        if not candidates:
            return None
        candidates.sort()
        return (-candidates[0][1]) / float(1024**3)

    def resolve_launch_options(
        self,
        *,
        precision: str | None = None,
        staged: bool = False,
        extra_env: dict[str, str] | None = None,
    ) -> tuple[str | None, bool, str | None]:
        """Resolve effective ``--precision`` and ``--staged`` flags for installed weights and GPU VRAM.

        Upstream ``acemusic`` only downgrades along fixed precision chains and falls back to ``lm/``
        (BF16) otherwise. When a bundle ships only ``lm-int8`` on a GPU whose auto plan recommends
        ``fp8``/``mxfp8``/``int4`` (e.g. RTX 4060 8 GB, RTX 3060 Ti 8 GB, RTX 5070) or has no auto
        precision (e.g. AMD), omitting ``--precision`` fails with
        ``FileNotFoundError: No model found in .../lm``. Selecting ``int8``/``bf16`` on ``<= 8 GB``
        GPUs also needs ``--staged`` to avoid double-worker VRAM exhaustion.
        """
        models = self.detect_models_status()
        installed_set = {
            _LM_DIR_TO_PRECISION[name]
            for name in models.get("lm_variants", ())
            if name in _LM_DIR_TO_PRECISION
        }
        if not installed_set:
            return precision, staged, None

        try:
            hw = self.hardware_info(extra_env=extra_env) if extra_env else self.hardware_info()
        except Exception as exc:
            print(f"[service] Hardware probe failed during launch option resolution: {exc}", file=sys.stderr, flush=True)
            return precision, staged, None
        if not isinstance(hw, dict) or hw.get("binary_missing"):
            return precision, staged, None

        rec = hw.get("recommended") if isinstance(hw.get("recommended"), dict) else {}
        if str(rec.get("runtime") or "").strip().lower() == "mlx":
            return precision, staged, None

        hw_info = hw.get("hardware") if isinstance(hw.get("hardware"), dict) else {}
        vram_gib = self._select_primary_gpu_vram_gib(hw_info.get("gpus"))

        notes: list[str] = []
        eff_precision = (precision or "").strip().lower() or None
        eff_staged = bool(staged)
        rec_prec = str(rec.get("precision") or "").strip().lower()
        target_prec = eff_precision or rec_prec

        fallback = next(p for p in _FALLBACK_PREFERENCE_ORDER if p in installed_set)
        chain = _ACEMUSIC_DOWNGRADE_CHAINS.get(target_prec)
        if chain is not None:
            native_match = next((p for p in chain if p in installed_set), None)
            if native_match is not None:
                expected_prec = native_match
            else:
                reason = "requested" if eff_precision else "recommended"
                notes.append(
                    f"{reason} '{target_prec}' has no installed match in {list(models.get('lm_variants') or ())}; "
                    f"selecting --precision {fallback}"
                )
                eff_precision = fallback
                expected_prec = fallback
        elif eff_precision is not None:
            expected_prec = eff_precision
        elif "bf16" in installed_set:
            expected_prec = "bf16"
        else:
            notes.append(
                f"no auto precision plan and default 'lm' is missing (have {list(models.get('lm_variants') or ())}); "
                f"selecting --precision {fallback}"
            )
            eff_precision = fallback
            expected_prec = fallback

        merged_allow_unstaged = (
            (extra_env or {}).get("TAPE_DECK_ALLOW_UNSTAGED_LOW_VRAM")
            or os.environ.get("TAPE_DECK_ALLOW_UNSTAGED_LOW_VRAM")
        )
        if (
            not eff_staged
            and merged_allow_unstaged != "1"
            and vram_gib is not None
            and 0.0 < vram_gib < _STREAMED_INT8_MIN_VRAM_GIB
            and expected_prec in ("int8", "bf16")
        ):
            eff_staged = True
            notes.append(
                f"enabling --staged for {expected_prec} on {vram_gib:.1f} GiB GPU "
                f"(streamed {expected_prec.upper()} requires >=10 GiB VRAM)"
            )

        return eff_precision, eff_staged, ("; ".join(notes) if notes else None)

    def start_service(
        self,
        *,
        precision: str | None = None,
        staged: bool = False,
        port: int | None = None,
        extra_env: dict[str, str] | None = None,
        managed: bool = True,
    ) -> dict[str, Any]:
        if gpu_env.working.locked():
            raise EngineBusy()
        # Single-flight guard: if another thread in this process is already starting the
        # service (e.g., desktop auto-start while user clicks Generate), wait for it.
        wait_event: threading.Event | None = None
        with self._service_lock:
            if self._starting:
                wait_event = self._start_done
        if wait_event is not None:
            wait_event.wait(timeout=300.0)
            if self._shutdown_requested.is_set():
                raise AceMusicError("Service startup cancelled because application is shutting down.")
            st = self.service_status()
            if st.get("running") and (st.get("info") or {}).get("readiness") == "ready":
                return st
            if st.get("running") and (st.get("info") or {}).get("readiness") == "warming":
                return self._wait_for_ready()

        status = self.service_status()
        if status.get("running"):
            with self._service_lock:
                if not self._owns_service:
                    self._external_service_detected = True
            readiness = (status.get("info") or {}).get("readiness")
            if readiness == "ready":
                return status
            if readiness == "warming":
                print("[service] Waiting for already-running service to finish warming up ...", file=sys.stderr, flush=True)
                return self._wait_for_ready()

        need_weights(self.paths.models_dir)
        eff_precision, eff_staged, launch_note = self.resolve_launch_options(
            precision=precision,
            staged=staged,
            extra_env=extra_env,
        )
        if launch_note:
            print(f"[service] Launch adjustment: {launch_note}", file=sys.stderr, flush=True)
        args = [
            "service",
            "start",
            "--models",
            str(self.paths.models_dir),
            "--out",
            str(self.paths.library_dir),
        ]
        target_port = port or self.port
        if target_port:
            args.extend(["--port", str(target_port)])
        if eff_precision:
            args.extend(["--precision", eff_precision])
        if eff_staged:
            args.append("--staged")

        with self._service_lock:
            self._shutdown_requested.clear()
            self._starting = True
            self._start_done.clear()
            self._effective_staged = bool(eff_staged)
            if managed:
                self._owns_service = True
                self._external_service_detected = False
            else:
                self._owns_service = False

        print(
            f"[service] Starting ACE Music V1 Flash service (models={self.paths.models_dir}, managed={managed}) ...",
            file=sys.stderr,
            flush=True,
        )
        try:
            bin_path = self.detect_binary()
            if not bin_path:
                if managed:
                    with self._service_lock:
                        self._owns_service = False
                raise AceMusicError(
                    f"ACE Music binary not found at {self.paths.acemusic_bin}. Run `tape-deck deploy` first."
                )

            env = self.build_env(extra_env)
            cmd = [str(bin_path), *args]
            popen_kwargs: dict[str, Any] = windows_no_window_kwargs(force=False)
            if _is_gui_worker_env():
                popen_kwargs["stdin"] = subprocess.DEVNULL
            proc = subprocess.Popen(cmd, cwd=str(self.paths.root), env=env, **popen_kwargs)
            with self._service_lock:
                self._start_proc = proc
            try:
                rc = proc.wait()
            except BaseException:
                if proc.poll() is None:
                    try:
                        proc.terminate()
                        proc.wait(timeout=3.0)
                    except Exception:
                        try:
                            proc.kill()
                        except Exception:
                            pass
                if managed:
                    self.cleanup_owned_service()
                raise
            finally:
                with self._service_lock:
                    if self._start_proc is proc:
                        self._start_proc = None

            if self._shutdown_requested.is_set() and managed:
                self.stop_service()
                raise AceMusicError("Service startup aborted during shutdown.")

            if rc != 0:
                if managed:
                    self.cleanup_owned_service()
                raise AceMusicError(f"ACE Music service failed to start (exit code {rc}). Check {self.service_log_path()}")

            return self.service_status()
        finally:
            with self._service_lock:
                self._starting = False
                self._start_done.set()

    def stop_service(self) -> dict[str, Any]:
        with self._service_lock:
            self._owns_service = False
            self._external_service_detected = False
            self._effective_staged = False
            proc = self._start_proc
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
            except Exception:
                pass
        if not self.detect_binary():
            return {"running": False, "host": self.resolve_host()}
        res = self.run_native(["service", "stop", "--json"], capture=True, check=False)
        parsed: dict[str, Any] | None = None
        if res.returncode == 0 and res.stdout.strip():
            try:
                parsed = json.loads(res.stdout)
            except json.JSONDecodeError:
                parsed = None
        # Brief verification wait so port/daemon finishes tearing down cleanly
        deadline = time.time() + 8.0
        while time.time() < deadline:
            if not self.service_status().get("running"):
                break
            time.sleep(0.5)
        if parsed is not None:
            return parsed
        return {"running": False, "host": self.resolve_host()}

    def cleanup_owned_service(self) -> bool:
        """Stop the ACE Music service ONLY if this process started and owns it."""
        self._shutdown_requested.set()
        with self._service_lock:
            owned = self._owns_service
            self._owns_service = False
            proc = self._start_proc
        if not owned:
            return False
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
            except Exception:
                pass
        print("[service] Stopping managed ACE Music service ...", file=sys.stderr, flush=True)
        try:
            self.stop_service()
        except Exception as exc:
            print(f"[service] Warning: failed to stop managed service cleanly: {exc}", file=sys.stderr, flush=True)
        return True

    def ensure_ready(self, auto_start: bool = True, managed: bool = True) -> dict[str, Any]:
        status = self.service_status()
        if status.get("running"):
            with self._service_lock:
                if not self._owns_service:
                    self._external_service_detected = True
            readiness = status.get("info", {}).get("readiness")
            if readiness == "ready":
                return status
            if readiness == "warming":
                print("[service] Waiting for models to finish warming up ...", file=sys.stderr, flush=True)
                return self._wait_for_ready()
        if not auto_start:
            raise AceMusicError(
                "ACE Music service is not running. Start it in Engine & Settings or via CLI."
            )
        return self.start_service(managed=managed)

    def ensure_service(self, auto_start: bool = True, managed: bool = True) -> dict[str, Any]:
        """Ensure the local ACE Music service is running and ready."""
        return self.ensure_ready(auto_start=auto_start, managed=managed)

    @staticmethod
    def _sanitize_header_filename(filename: str) -> str:
        cleaned = re.sub(r"[\x00-\x1f\x7f]+", "", filename).strip() or "audio.wav"
        try:
            cleaned.encode("ascii")
            return cleaned
        except UnicodeEncodeError:
            return urllib.parse.quote(cleaned, safe=".-_")

    @staticmethod
    def _extract_session_artifacts(
        events: list[dict[str, Any]],
        *,
        initial_seed: int | None = None,
    ) -> tuple[dict[str, Any], str | None, int | None, float | None]:
        plan: dict[str, Any] = {}
        score_abc: str | None = None
        actual_seed = initial_seed
        last_audio_end = 0
        sample_rate = 48000
        for ev in events:
            etype = ev.get("event")
            if etype == "status" and "seed" in ev and actual_seed is None:
                actual_seed = ev["seed"]
            elif etype == "metadata" and isinstance(ev.get("metadata"), dict):
                plan = ev["metadata"]
            elif etype in ("abc", "abc_final") and ev.get("text"):
                score_abc = ev.get("text")
            elif etype == "audio":
                last_audio_end = max(last_audio_end, int(ev.get("end", 0)))
                sample_rate = int(ev.get("sample_rate", sample_rate))
        actual_duration = (last_audio_end / sample_rate) if last_audio_end > 0 else None
        return plan, score_abc, actual_seed, actual_duration

    def _poll_and_download_session(
        self,
        session_id: str,
        output_path: Path,
        *,
        audio_format: str = "mp3",
        timeout: float = 900.0,
        progress_callback: Callable[[str], None] | None = None,
        progress_cb: Callable[[str], None] | None = None,
        event_cb: Callable[[dict[str, Any]], None] | None = None,
        cancel_event: threading.Event | None = None,
        initial_status: str = "running",
        target_duration: int | float | None = None,
        start_time: float | None = None,
    ) -> tuple[Path, list[dict[str, Any]], float]:
        """Poll a running session until completion (with queue-aware ENOENT retry & ABC draining) and download audio."""
        cb = progress_callback or progress_cb
        resolved_output = Path(output_path).expanduser().resolve()
        resolved_output.parent.mkdir(parents=True, exist_ok=True)

        fmt = (audio_format or resolved_output.suffix.lstrip(".") or "mp3").lower()
        if fmt not in SUPPORTED_AUDIO_FORMATS:
            raise AceMusicError(f"Unsupported audio format '{fmt}'. Choose mp3, flac, wav, or ogg.")
        if resolved_output.suffix.lower().lstrip(".") != fmt:
            resolved_output = resolved_output.with_suffix(f".{fmt}")

        quoted_id = urllib.parse.quote(session_id, safe="")
        t0 = start_time if start_time is not None else time.monotonic()
        deadline = time.monotonic() + float(timeout)

        seen_seq = 0
        plan: dict[str, Any] = {}
        last_audio_end = 0
        sample_rate = 48000
        status = initial_status
        last_reported_sec = -1.0
        enoent_retries = 0
        queued_notified = False
        reported_stage: tuple[str, int] | None = None
        collected_events: list[dict[str, Any]] = []

        while True:
            if cancel_event is not None and cancel_event.is_set():
                try:
                    self._http_json("POST", f"/api/sessions/{quoted_id}/stop", {}, timeout=10.0)
                except Exception:
                    pass
                raise AceMusicError("Generation cancelled by user")

            if time.monotonic() > deadline:
                raise AceMusicError(f"Timed out waiting for session {session_id} after {timeout:.0f}s")

            try:
                page = self._http_json(
                    "GET",
                    f"/api/sessions/{quoted_id}/events?since={seen_seq}&progress=1",
                    timeout=30.0,
                )
            except AceMusicError as exc:
                msg_low = str(exc).lower()
                is_transient_missing = (
                    "os error 2" in msg_low
                    or "no such file or directory" in msg_low
                    or "cannot find the file" in msg_low
                    or (seen_seq == 0 and "http 404" in msg_low)
                )
                if is_transient_missing:
                    # Check if the daemon still has this session queued or is busy with a prior song;
                    # acemusic only creates the session's events file once its GPU turn starts.
                    daemon_holding = False
                    try:
                        info = self._http_json("GET", "/api/info", timeout=5.0)
                        queued_ids = [
                            (q.get("id") if isinstance(q, dict) else str(q))
                            for q in (info.get("queued") or [])
                        ]
                        running_ids = [
                            (r.get("id") if isinstance(r, dict) else str(r))
                            for r in (info.get("running") or [])
                        ]
                        if session_id in queued_ids or session_id in running_ids or bool(info.get("busy")):
                            daemon_holding = True
                    except Exception:
                        pass

                    if daemon_holding:
                        if not queued_notified:
                            queued_notified = True
                            if cb:
                                cb("queued on GPU, waiting for previous track ...")
                            if event_cb:
                                event_cb({"stage": "queued", "session_id": session_id})
                        time.sleep(0.5)
                        continue

                    if enoent_retries < 120:
                        enoent_retries += 1
                        time.sleep(0.25)
                        continue
                raise

            enoent_retries = 0
            events = page.get("events", [])
            if event_cb:
                # The engine names its own stage and sends one event per written token: report each
                # stage once, and a score only when another bar is finished.
                for ev in events:
                    stage = ENGINE_STAGES.get(str(ev.get("stage"))) if ev.get("event") == "lm_progress" else None
                    bars = 0
                    if ev.get("event") in ("abc", "abc_final") and ev.get("text"):
                        stage, bars = "score", _count_bars(str(ev["text"]))
                    if stage and last_audio_end == 0 and (stage, bars) != reported_stage:
                        if bars or reported_stage is None or reported_stage[0] != stage:
                            event_cb({"stage": stage, "bars": bars} if stage == "score" else {"stage": stage})
                            reported_stage = (stage, bars)
            for ev in events:
                collected_events.append(ev)
                seen_seq = max(seen_seq, int(ev.get("seq", seen_seq)))
                etype = ev.get("event")
                if etype == "metadata" and isinstance(ev.get("metadata"), dict):
                    plan = ev["metadata"]
                    if cb:
                        cb(
                            f"plan: {plan.get('bpm', '?')} BPM | {plan.get('keyscale', '?')} | "
                            f"{plan.get('timesignature', '?')}/4 | target={plan.get('duration', '?')}s"
                        )
                    if event_cb:
                        event_cb({"stage": "plan", "plan": plan})
                elif etype == "audio":
                    last_audio_end = max(last_audio_end, int(ev.get("end", 0)))
                    sample_rate = int(ev.get("sample_rate", sample_rate))
                    audio_sec = last_audio_end / sample_rate
                    if event_cb:
                        target_dur = float(plan.get("duration") or target_duration or 30)
                        event_cb(
                            {
                                "stage": "audio",
                                "rendered_seconds": round(audio_sec, 1),
                                "target_seconds": round(target_dur, 1),
                            }
                        )
                    if cb and audio_sec - last_reported_sec >= 5.0:
                        last_reported_sec = audio_sec
                        cb(f"rendered {audio_sec:.1f}s audio ...")
                elif etype == "error":
                    raise AceMusicError(
                        f"Generation failed for session {session_id}: {ev.get('message', 'unknown error')}"
                    )

            status = page.get("status", status)
            if status == "complete":
                if len(events) >= 256:
                    continue
                break
            if status in ("failed", "stopped", "paused"):
                raise AceMusicError(
                    f"Session {session_id} ended with unexpected status '{status}'."
                )
            time.sleep(0.6)

        audio_bytes: bytes | None = None
        for attempt in range(4):
            try:
                audio_bytes = self._http_bytes(f"/api/sessions/{quoted_id}/{fmt}", timeout=180.0)
                break
            except AceMusicError as exc:
                msg_low = str(exc).lower()
                if attempt < 3 and (
                    "os error 2" in msg_low
                    or "no such file" in msg_low
                    or "cannot find the file" in msg_low
                ):
                    time.sleep(0.3)
                    continue
                raise
        assert audio_bytes is not None
        resolved_output.write_bytes(audio_bytes)
        elapsed = time.monotonic() - t0
        return resolved_output, collected_events, elapsed

    def compose_score_only(
        self,
        caption: str,
        lyrics: str = "",
        duration: float | None = None,
        bpm: int | None = None,
        keyscale: str | None = None,
        timesignature: int | str | None = None,
        language: str | None = None,
        seed: int | None = None,
        sampling: dict[str, Any] | None = None,
        plan_caption: str | None = None,
        plan_caption_prompt: bool = False,
        auto_start: bool = True,
        timeout: float = 180.0,
        progress_cb: Callable[[dict[str, Any]], None] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> dict[str, Any]:
        """Run Plan + ABC Score ONLY via POST /api/sessions with abc=True, music=False (~4s on GPU)."""
        clean_caption = str(caption or "").strip()
        if not clean_caption:
            raise AceMusicError("caption must be a non-empty string for compose_score_only.")

        self.ensure_ready(auto_start=auto_start)

        payload: dict[str, Any] = {
            "caption": clean_caption,
            "abc": True,
            "music": False,
        }
        if lyrics:
            payload["lyrics"] = lyrics
        if duration is not None:
            payload["duration"] = duration
        if bpm is not None:
            payload["bpm"] = bpm
        if keyscale:
            payload["keyscale"] = keyscale
        if timesignature is not None:
            payload["timesignature"] = timesignature
        if seed is not None and seed >= 0:
            payload["seed"] = seed
        if language:
            payload["language"] = language
        if plan_caption:
            payload["plan_caption"] = plan_caption
            if plan_caption_prompt:
                payload["plan_caption_prompt"] = True
        if sampling:
            payload["sampling"] = sampling

        t0 = time.monotonic()
        created = self._http_json("POST", "/api/sessions", payload, timeout=30.0)
        session_id = str(created.get("id") or created.get("session_id") or "").strip()
        if not session_id:
            raise AceMusicError(f"Score-only session creation response missing id: {created}")
        initial_seed = (created.get("options") or {}).get("seed", seed)

        if progress_cb:
            progress_cb({"stage": "created", "session_id": session_id, "seed": initial_seed})

        quoted_id = urllib.parse.quote(session_id, safe="")
        deadline = time.monotonic() + float(timeout)
        seen_seq = 0
        status = str(created.get("status") or "running")
        enoent_retries = 0
        queued_notified = False
        reported_stage: tuple[str, int] | None = None
        collected_events: list[dict[str, Any]] = []

        while True:
            if cancel_event is not None and cancel_event.is_set():
                try:
                    self._http_json("POST", f"/api/sessions/{quoted_id}/stop", {}, timeout=10.0)
                except Exception:
                    pass
                raise AceMusicError("Score-only composition cancelled by user")

            if time.monotonic() > deadline:
                try:
                    self._http_json("POST", f"/api/sessions/{quoted_id}/stop", {}, timeout=10.0)
                except Exception:
                    pass
                raise AceMusicError(
                    f"Timed out waiting for score-only session {session_id} after {timeout:.0f}s"
                )

            try:
                page = self._http_json(
                    "GET",
                    f"/api/sessions/{quoted_id}/events?since={seen_seq}&progress=1",
                    timeout=30.0,
                )
            except AceMusicError as exc:
                msg_low = str(exc).lower()
                is_transient_missing = (
                    "os error 2" in msg_low
                    or "no such file or directory" in msg_low
                    or "cannot find the file" in msg_low
                    or (seen_seq == 0 and "http 404" in msg_low)
                )
                if is_transient_missing:
                    daemon_holding = False
                    try:
                        info = self._http_json("GET", "/api/info", timeout=5.0)
                        queued_ids = [
                            (q.get("id") if isinstance(q, dict) else str(q))
                            for q in (info.get("queued") or [])
                        ]
                        running_ids = [
                            (r.get("id") if isinstance(r, dict) else str(r))
                            for r in (info.get("running") or [])
                        ]
                        if session_id in queued_ids or session_id in running_ids or bool(info.get("busy")):
                            daemon_holding = True
                    except Exception:
                        pass

                    if daemon_holding:
                        if not queued_notified:
                            queued_notified = True
                            if progress_cb:
                                progress_cb({"stage": "queued", "session_id": session_id})
                        time.sleep(0.3)
                        continue

                    if enoent_retries < 120:
                        enoent_retries += 1
                        time.sleep(0.2)
                        continue
                raise

            enoent_retries = 0
            events = page.get("events", [])
            if progress_cb:
                for ev in events:
                    stage = (
                        ENGINE_STAGES.get(str(ev.get("stage")))
                        if ev.get("event") == "lm_progress"
                        else None
                    )
                    bars = 0
                    if ev.get("event") in ("abc", "abc_final") and ev.get("text"):
                        stage, bars = "score", _count_bars(str(ev["text"]))
                    if stage and (stage, bars) != reported_stage:
                        if bars or reported_stage is None or reported_stage[0] != stage:
                            progress_cb(
                                {"stage": stage, "bars": bars} if stage == "score" else {"stage": stage}
                            )
                            reported_stage = (stage, bars)

            for ev in events:
                collected_events.append(ev)
                seen_seq = max(seen_seq, int(ev.get("seq", seen_seq)))
                etype = ev.get("event")
                if etype == "metadata" and isinstance(ev.get("metadata"), dict):
                    if progress_cb:
                        progress_cb({"stage": "plan", "plan": ev["metadata"]})
                elif etype == "error":
                    raise AceMusicError(
                        f"Score-only composition failed for session {session_id}: "
                        f"{ev.get('message', 'unknown error')}"
                    )

            status = str(page.get("status", status))
            if status == "complete":
                if len(events) >= 256:
                    continue
                break
            if status in ("failed", "stopped", "paused", "cancelled", "canceled"):
                raise AceMusicError(
                    f"Score-only session {session_id} ended with unexpected status '{status}'."
                )
            time.sleep(0.25)

        plan, score_abc, _actual_seed, _actual_duration = self._extract_session_artifacts(
            collected_events,
            initial_seed=initial_seed,
        )

        if not (score_abc and score_abc.strip()):
            try:
                score_resp = self._http_json("POST", f"/api/sessions/{quoted_id}/score", {}, timeout=15.0)
                if isinstance(score_resp, dict):
                    cand = (
                        score_resp.get("abc")
                        or score_resp.get("score_abc")
                        or score_resp.get("score")
                        or score_resp.get("text")
                    )
                    if isinstance(cand, str) and cand.strip():
                        score_abc = cand
            except (AceMusicError, ValueError, OSError):
                pass

        if not (score_abc and score_abc.strip()):
            try:
                vis_resp = self._http_json("GET", f"/api/sessions/{quoted_id}/visuals", timeout=15.0)
                if isinstance(vis_resp, dict):
                    cand = (
                        vis_resp.get("score_abc")
                        or vis_resp.get("abc")
                        or vis_resp.get("score")
                        or vis_resp.get("text")
                    )
                    if isinstance(cand, str) and cand.strip():
                        score_abc = cand
            except (AceMusicError, ValueError, OSError):
                pass

        if not (score_abc and score_abc.strip()) or not plan:
            try:
                sess_resp = self._http_json("GET", f"/api/sessions/{quoted_id}", timeout=15.0)
                if isinstance(sess_resp, dict):
                    if not (score_abc and score_abc.strip()):
                        cand = (
                            sess_resp.get("score_abc")
                            or sess_resp.get("abc")
                            or sess_resp.get("score")
                        )
                        if isinstance(cand, str) and cand.strip():
                            score_abc = cand
                    if not plan:
                        if isinstance(sess_resp.get("plan"), dict):
                            plan = sess_resp["plan"]
                        elif isinstance(sess_resp.get("metadata"), dict):
                            plan = sess_resp["metadata"]
            except (AceMusicError, ValueError, OSError):
                pass

        if not (score_abc and score_abc.strip()):
            raise AceMusicError(
                f"Score-only composition for session {session_id} produced no ABC score."
            )

        elapsed = time.monotonic() - t0
        return {
            "session_id": session_id,
            "plan": plan,
            "score_abc": score_abc,
            "elapsed_seconds": round(elapsed, 2),
        }

    def generate(
        self,
        caption: str,
        output_path: Path,
        *,
        lyrics: str = "",
        duration: int | float | None = None,
        bpm: int | None = None,
        keyscale: str | None = None,
        timesignature: int | None = None,
        seed: int | None = None,
        language: str | None = None,
        abc: bool = False,
        plan_caption: str | None = None,
        plan_caption_prompt: bool = False,
        sampler: str | None = None,
        steps: int | None = None,
        sampling: dict[str, Any] | None = None,
        cfg_scale: float | None = None,
        score: str | None = None,
        score_semitones: int | None = None,
        score_octaves: int | None = None,
        concurrency: int | None = None,
        hissyfilter: float | None = None,
        audio_format: str | None = None,
        auto_start: bool = True,
        save_metadata: bool = True,
        progress_cb: Callable[[str], None] | None = None,
        event_cb: Callable[[dict[str, Any]], None] | None = None,
        cancel_event: threading.Event | None = None,
        timeout: float = 900.0,
    ) -> GenerationResult:
        """Generate a song via the local HTTP API and save audio + optional metadata."""
        self.ensure_ready(auto_start=auto_start)

        output_path = Path(output_path).expanduser().resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)

        fmt = (audio_format or output_path.suffix.lstrip(".") or "mp3").lower()
        if fmt not in SUPPORTED_AUDIO_FORMATS:
            raise AceMusicError(f"Unsupported audio format '{fmt}'. Choose mp3, flac, wav, or ogg.")
        if output_path.suffix.lower().lstrip(".") != fmt:
            output_path = output_path.with_suffix(f".{fmt}")

        payload: dict[str, Any] = {"caption": caption}
        if lyrics:
            payload["lyrics"] = lyrics
        if duration is not None:
            payload["duration"] = duration
        if bpm is not None:
            payload["bpm"] = bpm
        if keyscale:
            payload["keyscale"] = keyscale
        if timesignature is not None:
            payload["timesignature"] = timesignature
        if seed is not None and seed >= 0:
            payload["seed"] = seed
        if language:
            payload["language"] = language
        payload["abc"] = bool(abc)
        if plan_caption:
            payload["plan_caption"] = plan_caption
            if plan_caption_prompt:
                payload["plan_caption_prompt"] = True
        if sampler:
            payload["sampler"] = sampler
        if steps is not None:
            payload["steps"] = int(steps)
        if sampling:
            payload["sampling"] = sampling
        if cfg_scale is not None and float(cfg_scale) >= 1.0:
            payload["cfg_scale"] = float(cfg_scale)
        if score and score.strip():
            payload["score"] = score.strip()
            if score_semitones:
                payload["score_semitones"] = int(score_semitones)
            if score_octaves:
                payload["score_octaves"] = int(score_octaves)
        if concurrency is not None and int(concurrency) >= 1:
            payload["concurrency"] = min(4, int(concurrency))
        hf = _normalize_hissyfilter(hissyfilter)
        if hf is not None:
            payload["hissyfilter"] = hf

        t0 = time.monotonic()
        created = self._http_json("POST", "/api/sessions", payload, timeout=30.0)
        session_id = created["id"]
        initial_seed = created.get("options", {}).get("seed", seed)

        if progress_cb:
            progress_cb(f"session {session_id[:8]} created (seed={initial_seed})")
        if event_cb:
            event_cb({"stage": "created", "session_id": session_id, "seed": initial_seed})

        saved_path, events, elapsed = self._poll_and_download_session(
            session_id,
            output_path,
            audio_format=fmt,
            timeout=timeout,
            progress_callback=progress_cb,
            event_cb=event_cb,
            cancel_event=cancel_event,
            initial_status=created.get("status", "running"),
            target_duration=duration,
            start_time=t0,
        )
        plan, score_abc, actual_seed, actual_duration = self._extract_session_artifacts(
            events,
            initial_seed=initial_seed,
        )

        score_path: Path | None = None
        if score_abc:
            score_path = saved_path.with_suffix(".abc")
            score_path.write_text(score_abc, encoding="utf-8")

        result = GenerationResult(
            session_id=session_id,
            output_path=saved_path,
            audio_format=fmt,
            elapsed_seconds=elapsed,
            duration_seconds=actual_duration,
            seed=actual_seed,
            caption=caption,
            plan=plan,
            score_abc=score_abc,
            score_path=score_path,
        )
        if save_metadata:
            metadata_path = saved_path.with_suffix(".meta.json")
            result.metadata_path = metadata_path
            metadata_path.write_text(
                json.dumps(result.to_dict(), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

        if progress_cb:
            dur_str = f"{actual_duration:.1f}s" if actual_duration else "done"
            progress_cb(f"saved {saved_path.name} ({dur_str} audio in {elapsed:.1f}s)")

        return result

    def retake_session(
        self,
        session_id: str,
        cut_seconds: float | None = None,
        output_path: Path | None = None,
        *,
        abc_prefix: str | None = None,
        seed: int | None = None,
        hissyfilter: float | None = None,
        audio_format: str = "mp3",
        target_duration: float | None = None,
        timeout: float = 900.0,
        auto_start: bool = True,
        save_metadata: bool = True,
        progress_callback: Callable[[str], None] | None = None,
        progress_cb: Callable[[str], None] | None = None,
        event_cb: Callable[[dict[str, Any]], None] | None = None,
        cancel_event: threading.Event | None = None,
        extra_meta: dict[str, Any] | None = None,
    ) -> GenerationResult:
        """Regenerate a session from an audio cut point or ABC score prefix via POST /api/sessions/{id}/retake."""
        clean_id = (session_id or "").strip()
        if not clean_id:
            raise AceMusicError("session_id must be a non-empty string.")
        if output_path is None:
            raise AceMusicError("output_path is required.")

        use_abc_prefix = isinstance(abc_prefix, str) and bool(abc_prefix.strip())
        clean_abc_prefix = (
            abc_prefix.replace("\r\n", "\n").replace("\r", "\n")
            if use_abc_prefix
            else None
        )
        if use_abc_prefix:
            cut_val = 0.0
            if cut_seconds is not None:
                try:
                    cut_val = float(cut_seconds)
                except (TypeError, ValueError) as exc:
                    raise AceMusicError(f"Invalid cut_seconds value: {cut_seconds!r}") from exc
                if not math.isfinite(cut_val) or cut_val < 0.0:
                    raise AceMusicError(f"cut_seconds must be a finite number >= 0, got {cut_seconds!r}.")
        else:
            try:
                cut_val = float(cut_seconds)  # type: ignore[arg-type]
            except (TypeError, ValueError) as exc:
                raise AceMusicError(f"Invalid cut_seconds value: {cut_seconds!r}") from exc
            if not math.isfinite(cut_val) or cut_val < 0.0:
                raise AceMusicError(f"cut_seconds must be a finite number >= 0, got {cut_seconds!r}.")

        fmt_req = (audio_format or "").strip().lower()
        if fmt_req not in SUPPORTED_AUDIO_FORMATS:
            raise AceMusicError(f"Unsupported audio format '{audio_format}'. Choose mp3, flac, wav, or ogg.")

        self.ensure_ready(auto_start=auto_start)
        resolved_seed = (
            int(seed)
            if (seed is not None and int(seed) >= 0)
            else random.randint(1, 2**31 - 1)
        )

        cb = progress_callback or progress_cb
        t0 = time.monotonic()
        quoted_id = urllib.parse.quote(clean_id, safe="")
        req_body: dict[str, Any] = (
            {"abc_prefix": clean_abc_prefix, "seed": resolved_seed, "music": True}
            if use_abc_prefix
            else {"seconds": cut_val, "seed": resolved_seed}
        )
        hf = _normalize_hissyfilter(hissyfilter, allow_zero=True)
        if hf is not None:
            req_body["hissyfilter"] = hf
        resp = self._http_json(
            "POST",
            f"/api/sessions/{quoted_id}/retake",
            req_body,
            timeout=30.0,
        )
        new_session_id = str(resp.get("session_id") or resp.get("id") or "").strip()
        if not new_session_id:
            raise AceMusicError(f"Retake response missing session_id: {resp}")

        if cb:
            if use_abc_prefix:
                cb(f"score retake session {new_session_id[:8]} created from {clean_id[:8]} (seed={resolved_seed})")
            else:
                cb(f"retake session {new_session_id[:8]} created from {clean_id[:8]} at {cut_val:.2f}s (seed={resolved_seed})")
        if event_cb:
            ev_payload: dict[str, Any] = {
                "stage": "created",
                "session_id": new_session_id,
                "parent_session_id": clean_id,
                "retake_at_seconds": cut_val,
                "seed": resolved_seed,
            }
            if use_abc_prefix:
                ev_payload["retake_mode"] = "abc_prefix"
            event_cb(ev_payload)

        saved_path, events, elapsed = self._poll_and_download_session(
            new_session_id,
            output_path,
            audio_format=fmt_req,
            timeout=timeout,
            progress_callback=cb,
            event_cb=event_cb,
            cancel_event=cancel_event,
            initial_status=str(resp.get("status") or "running"),
            target_duration=target_duration,
            start_time=t0,
        )
        plan, score_abc, actual_seed, actual_duration = self._extract_session_artifacts(
            events,
            initial_seed=resolved_seed,
        )

        score_path: Path | None = None
        if score_abc:
            score_path = saved_path.with_suffix(".abc")
            score_path.write_text(score_abc, encoding="utf-8")

        fmt = saved_path.suffix.lstrip(".").lower() or audio_format.lower()
        default_caption = (
            f"Score retake of {clean_id}"
            if use_abc_prefix
            else f"Retake of {clean_id} at {cut_val:.2f}s"
        )
        caption = str(plan.get("caption") or default_caption)
        result = GenerationResult(
            session_id=new_session_id,
            output_path=saved_path,
            audio_format=fmt,
            elapsed_seconds=elapsed,
            duration_seconds=actual_duration,
            seed=actual_seed,
            caption=caption,
            plan=plan,
            score_abc=score_abc,
            score_path=score_path,
        )
        if save_metadata:
            metadata_path = saved_path.with_suffix(".meta.json")
            result.metadata_path = metadata_path
            meta_payload = result.to_dict()
            if extra_meta:
                meta_payload.update(extra_meta)
            meta_payload["parent_session_id"] = clean_id
            meta_payload["retake_at_seconds"] = cut_val
            if use_abc_prefix:
                meta_payload["retake_mode"] = "abc_prefix"
            meta_payload["seed"] = actual_seed
            meta_payload["session_id"] = new_session_id
            metadata_path.write_text(
                json.dumps(meta_payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

        if cb:
            dur_str = f"{actual_duration:.1f}s" if actual_duration else "done"
            cb(f"saved retake {saved_path.name} ({dur_str} audio in {elapsed:.1f}s)")

        return result

    def retake(
        self,
        session_id: str,
        cut_seconds: float | None = None,
        output_path: Path | None = None,
        *,
        abc_prefix: str | None = None,
        seed: int | None = None,
        hissyfilter: float | None = None,
        audio_format: str = "mp3",
        target_duration: float | None = None,
        timeout: float = 900.0,
        auto_start: bool = True,
        save_metadata: bool = True,
        progress_callback: Callable[[str], None] | None = None,
        progress_cb: Callable[[str], None] | None = None,
        event_cb: Callable[[dict[str, Any]], None] | None = None,
        cancel_event: threading.Event | None = None,
        extra_meta: dict[str, Any] | None = None,
    ) -> GenerationResult:
        """Alias for retake_session supporting both audio cut_seconds and score abc_prefix retakes."""
        return self.retake_session(
            session_id,
            cut_seconds=cut_seconds,
            output_path=output_path,
            abc_prefix=abc_prefix,
            seed=seed,
            hissyfilter=hissyfilter,
            audio_format=audio_format,
            target_duration=target_duration,
            timeout=timeout,
            auto_start=auto_start,
            save_metadata=save_metadata,
            progress_callback=progress_callback,
            progress_cb=progress_cb,
            event_cb=event_cb,
            cancel_event=cancel_event,
            extra_meta=extra_meta,
        )

    def update_song_meta(
        self,
        session_id: str,
        *,
        title: str | None = None,
        caption: str | None = None,
        lyrics: str | None = None,
        timeout: float = 30.0,
        auto_start: bool = True,
    ) -> dict[str, Any]:
        """Update session song metadata via POST /api/sessions/{id}/song."""
        clean_id = (session_id or "").strip()
        if not clean_id:
            raise AceMusicError("session_id must be a non-empty string.")
        payload: dict[str, Any] = {}
        if title is not None:
            payload["title"] = title
        if caption is not None:
            payload["caption"] = caption
        if lyrics is not None:
            payload["lyrics"] = lyrics
        self.ensure_ready(auto_start=auto_start)
        quoted_id = urllib.parse.quote(clean_id, safe="")
        return self._http_json("POST", f"/api/sessions/{quoted_id}/song", payload, timeout=timeout)

    def encode_session(
        self,
        session_id: str,
        *,
        timeout: float = 600.0,
        auto_start: bool = True,
    ) -> dict[str, Any]:
        """Encode an uploaded audio session into editable latent frames via POST /api/sessions/{id}/encode."""
        clean_id = (session_id or "").strip()
        if not clean_id:
            raise AceMusicError("session_id must be a non-empty string.")
        self.ensure_ready(auto_start=auto_start)
        quoted_id = urllib.parse.quote(clean_id, safe="")
        return self._http_json("POST", f"/api/sessions/{quoted_id}/encode", {}, timeout=timeout)

    def replace_section(
        self,
        session_id: str,
        start_seconds: float,
        end_seconds: float,
        output_path: Path,
        *,
        length_seconds: float | None = None,
        lyrics: str | None = None,
        caption: str | None = None,
        next_line: int | None = None,
        seed: int | None = None,
        hissyfilter: float | None = None,
        audio_format: str = "mp3",
        target_duration: float | None = None,
        timeout: float = 900.0,
        auto_start: bool = True,
        save_metadata: bool = True,
        progress_callback: Callable[[str], None] | None = None,
        progress_cb: Callable[[str], None] | None = None,
        event_cb: Callable[[dict[str, Any]], None] | None = None,
        cancel_event: threading.Event | None = None,
        extra_meta: dict[str, Any] | None = None,
    ) -> GenerationResult:
        """Replace, insert, or cut a section of an existing session via POST /api/sessions/{id}/retake."""
        clean_id = (session_id or "").strip()
        if not clean_id:
            raise AceMusicError("session_id must be a non-empty string.")
        if output_path is None:
            raise AceMusicError("output_path is required.")

        try:
            start_val = float(start_seconds)
            end_val = float(end_seconds)
        except (TypeError, ValueError) as exc:
            raise AceMusicError(f"Invalid start_seconds/end_seconds: {start_seconds!r}, {end_seconds!r}") from exc
        if not math.isfinite(start_val) or start_val < 0.0:
            raise AceMusicError(f"start_seconds must be a finite number >= 0, got {start_seconds!r}.")
        if not math.isfinite(end_val) or end_val < start_val:
            raise AceMusicError(f"end_seconds ({end_seconds!r}) must be finite and >= start_seconds ({start_seconds!r}).")

        length_val: float | None = None
        if length_seconds is not None:
            try:
                length_val = float(length_seconds)
            except (TypeError, ValueError) as exc:
                raise AceMusicError(f"Invalid length_seconds: {length_seconds!r}") from exc
            if not math.isfinite(length_val) or length_val < 0.0:
                raise AceMusicError(f"length_seconds must be finite and >= 0, got {length_seconds!r}.")

        if start_val == end_val and (length_val is None or length_val <= 0.0):
            raise AceMusicError(
                "When start_seconds == end_seconds (insert mode), length_seconds must be > 0."
            )

        generating_new_frames = length_val is None or length_val > 0.0
        if generating_new_frames and start_val <= 0.0:
            raise AceMusicError(
                "start_seconds must be > 0 when generating new frames (replace or insert). "
                "Only pure cut (length_seconds=0) may start at 0s."
            )

        fmt_req = (audio_format or "").strip().lower()
        if fmt_req not in SUPPORTED_AUDIO_FORMATS:
            raise AceMusicError(f"Unsupported audio format '{audio_format}'. Choose mp3, flac, wav, or ogg.")

        self.ensure_ready(auto_start=auto_start)
        resolved_seed = (
            int(seed)
            if (seed is not None and int(seed) >= 0)
            else random.randint(1, 2**31 - 1)
        )

        cb = progress_callback or progress_cb
        t0 = time.monotonic()
        quoted_id = urllib.parse.quote(clean_id, safe="")
        req_body: dict[str, Any] = {
            "seconds": start_val,
            "until": end_val,
            "seed": resolved_seed,
        }
        if length_val is not None:
            req_body["length"] = length_val
        if lyrics is not None:
            req_body["lyrics"] = lyrics
        if caption is not None:
            req_body["caption"] = caption
        if next_line is not None:
            req_body["next_line"] = int(next_line)
        hf = _normalize_hissyfilter(hissyfilter, allow_zero=True)
        if hf is not None:
            req_body["hissyfilter"] = hf

        resp = self._http_json(
            "POST",
            f"/api/sessions/{quoted_id}/retake",
            req_body,
            timeout=30.0,
        )
        new_session_id = str(resp.get("session_id") or resp.get("id") or "").strip()
        if not new_session_id:
            raise AceMusicError(f"Section edit response missing session_id: {resp}")

        section_edit_info = {
            "start": start_val,
            "end": end_val,
            "length": length_val,
        }
        if cb:
            cb(
                f"section edit session {new_session_id[:8]} created from {clean_id[:8]} "
                f"[{start_val:.2f}s..{end_val:.2f}s] (seed={resolved_seed})"
            )
        if event_cb:
            event_cb(
                {
                    "stage": "created",
                    "session_id": new_session_id,
                    "parent_session_id": clean_id,
                    "retake_mode": "section_edit",
                    "section_edit": section_edit_info,
                    "seed": resolved_seed,
                }
            )

        saved_path, events, elapsed = self._poll_and_download_session(
            new_session_id,
            output_path,
            audio_format=fmt_req,
            timeout=timeout,
            progress_callback=cb,
            event_cb=event_cb,
            cancel_event=cancel_event,
            initial_status=str(resp.get("status") or "running"),
            target_duration=target_duration,
            start_time=t0,
        )
        plan, score_abc, actual_seed, actual_duration = self._extract_session_artifacts(
            events,
            initial_seed=resolved_seed,
        )

        score_path: Path | None = None
        if score_abc:
            score_path = saved_path.with_suffix(".abc")
            score_path.write_text(score_abc, encoding="utf-8")

        fmt = saved_path.suffix.lstrip(".").lower() or fmt_req
        resolved_caption = str(
            plan.get("caption")
            or caption
            or f"Section edit of {clean_id} [{start_val:.2f}s..{end_val:.2f}s]"
        )
        result = GenerationResult(
            session_id=new_session_id,
            output_path=saved_path,
            audio_format=fmt,
            elapsed_seconds=elapsed,
            duration_seconds=actual_duration,
            seed=actual_seed,
            caption=resolved_caption,
            plan=plan,
            score_abc=score_abc,
            score_path=score_path,
        )
        if save_metadata:
            metadata_path = saved_path.with_suffix(".meta.json")
            result.metadata_path = metadata_path
            meta_payload = result.to_dict()
            if extra_meta:
                meta_payload.update(extra_meta)
            meta_payload["parent_session_id"] = clean_id
            meta_payload["retake_mode"] = "section_edit"
            meta_payload["section_edit"] = section_edit_info
            meta_payload["seed"] = actual_seed
            meta_payload["session_id"] = new_session_id
            metadata_path.write_text(
                json.dumps(meta_payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

        if cb:
            dur_str = f"{actual_duration:.1f}s" if actual_duration else "done"
            cb(f"saved section edit {saved_path.name} ({dur_str} audio in {elapsed:.1f}s)")

        return result

    def rerender_session(
        self,
        session_id: str,
        output_path: Path,
        *,
        strength: float | None = None,
        seed: int | None = None,
        caption: str | None = None,
        lyrics: str | None = None,
        hissyfilter: float | None = None,
        audio_format: str = "mp3",
        target_duration: float | None = None,
        timeout: float = 900.0,
        auto_start: bool = True,
        save_metadata: bool = True,
        progress_callback: Callable[[str], None] | None = None,
        progress_cb: Callable[[str], None] | None = None,
        event_cb: Callable[[dict[str, Any]], None] | None = None,
        cancel_event: threading.Event | None = None,
        extra_meta: dict[str, Any] | None = None,
    ) -> GenerationResult:
        """Re-render / remaster an existing session via POST /api/sessions/{id}/retake with rerender=True."""
        clean_id = (session_id or "").strip()
        if not clean_id:
            raise AceMusicError("session_id must be a non-empty string.")
        if output_path is None:
            raise AceMusicError("output_path is required.")

        strength_val: float | None = None
        if strength is not None:
            try:
                raw_strength = float(strength)
            except (TypeError, ValueError) as exc:
                raise AceMusicError(f"Invalid strength value: {strength!r}") from exc
            if not math.isfinite(raw_strength) or raw_strength <= 0.0 or raw_strength > 1.0:
                raise AceMusicError(f"strength must be a finite number in (0.0, 1.0], got {strength!r}.")
            strength_val = raw_strength

        fmt_req = (audio_format or "").strip().lower()
        if fmt_req not in SUPPORTED_AUDIO_FORMATS:
            raise AceMusicError(f"Unsupported audio format '{audio_format}'. Choose mp3, flac, wav, or ogg.")

        self.ensure_ready(auto_start=auto_start)
        resolved_seed = (
            int(seed)
            if (seed is not None and int(seed) >= 0)
            else random.randint(1, 2**31 - 1)
        )

        cb = progress_callback or progress_cb
        t0 = time.monotonic()
        quoted_id = urllib.parse.quote(clean_id, safe="")
        req_body: dict[str, Any] = {
            "rerender": True,
            "seed": resolved_seed,
        }
        if strength_val is not None:
            req_body["strength"] = strength_val
        if caption is not None:
            req_body["caption"] = caption
        if lyrics is not None:
            req_body["lyrics"] = lyrics
        hf = _normalize_hissyfilter(hissyfilter, allow_zero=True)
        if hf is not None:
            req_body["hissyfilter"] = hf

        resp = self._http_json(
            "POST",
            f"/api/sessions/{quoted_id}/retake",
            req_body,
            timeout=30.0,
        )
        new_session_id = str(resp.get("session_id") or resp.get("id") or "").strip()
        if not new_session_id:
            raise AceMusicError(f"Rerender response missing session_id: {resp}")

        if cb:
            str_txt = f" strength={strength_val:.2f}" if strength_val is not None else ""
            cb(f"rerender session {new_session_id[:8]} created from {clean_id[:8]}{str_txt} (seed={resolved_seed})")
        if event_cb:
            event_cb(
                {
                    "stage": "created",
                    "session_id": new_session_id,
                    "parent_session_id": clean_id,
                    "retake_mode": "rerender",
                    "rerender_strength": strength_val,
                    "seed": resolved_seed,
                }
            )

        saved_path, events, elapsed = self._poll_and_download_session(
            new_session_id,
            output_path,
            audio_format=fmt_req,
            timeout=timeout,
            progress_callback=cb,
            event_cb=event_cb,
            cancel_event=cancel_event,
            initial_status=str(resp.get("status") or "running"),
            target_duration=target_duration,
            start_time=t0,
        )
        plan, score_abc, actual_seed, actual_duration = self._extract_session_artifacts(
            events,
            initial_seed=resolved_seed,
        )

        score_path: Path | None = None
        if score_abc:
            score_path = saved_path.with_suffix(".abc")
            score_path.write_text(score_abc, encoding="utf-8")

        fmt = saved_path.suffix.lstrip(".").lower() or fmt_req
        resolved_caption = str(
            plan.get("caption")
            or caption
            or f"Rerender of {clean_id}"
        )
        result = GenerationResult(
            session_id=new_session_id,
            output_path=saved_path,
            audio_format=fmt,
            elapsed_seconds=elapsed,
            duration_seconds=actual_duration,
            seed=actual_seed,
            caption=resolved_caption,
            plan=plan,
            score_abc=score_abc,
            score_path=score_path,
        )
        if save_metadata:
            metadata_path = saved_path.with_suffix(".meta.json")
            result.metadata_path = metadata_path
            meta_payload = result.to_dict()
            if extra_meta:
                meta_payload.update(extra_meta)
            meta_payload["parent_session_id"] = clean_id
            meta_payload["retake_mode"] = "rerender"
            meta_payload["rerender_strength"] = strength_val
            meta_payload["seed"] = actual_seed
            meta_payload["session_id"] = new_session_id
            metadata_path.write_text(
                json.dumps(meta_payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

        if cb:
            dur_str = f"{actual_duration:.1f}s" if actual_duration else "done"
            cb(f"saved rerender {saved_path.name} ({dur_str} audio in {elapsed:.1f}s)")

        return result

    def get_stems(
        self,
        session_id: str,
        *,
        auto_start: bool = True,
        timeout: float = 30.0,
    ) -> dict[str, Any]:
        """Fetch stem separation status/list via GET /api/sessions/{id}/stems."""
        clean_id = (session_id or "").strip()
        if not clean_id:
            raise AceMusicError("session_id must be a non-empty string.")
        self.ensure_ready(auto_start=auto_start)
        quoted_id = urllib.parse.quote(clean_id, safe="")
        return self._http_json("GET", f"/api/sessions/{quoted_id}/stems", timeout=timeout)

    def start_stems(
        self,
        session_id: str,
        *,
        model: str | None = None,
        auto_start: bool = True,
        timeout: float = 60.0,
    ) -> dict[str, Any]:
        """Start stem separation via POST /api/sessions/{id}/stems."""
        clean_id = (session_id or "").strip()
        if not clean_id:
            raise AceMusicError("session_id must be a non-empty string.")
        self.ensure_ready(auto_start=auto_start)
        quoted_id = urllib.parse.quote(clean_id, safe="")
        payload: dict[str, Any] = {"model": model} if model else {}
        return self._http_json("POST", f"/api/sessions/{quoted_id}/stems", payload, timeout=timeout)

    def cancel_stems(
        self,
        session_id: str,
        *,
        auto_start: bool = False,
        timeout: float = 15.0,
    ) -> dict[str, Any]:
        """Cancel an in-progress stem separation via POST /api/sessions/{id}/stems/cancel."""
        clean_id = (session_id or "").strip()
        if not clean_id:
            raise AceMusicError("session_id must be a non-empty string.")
        if auto_start:
            self.ensure_ready(auto_start=True)
        quoted_id = urllib.parse.quote(clean_id, safe="")
        return self._http_json("POST", f"/api/sessions/{quoted_id}/stems/cancel", {}, timeout=timeout)

    def download_stem(
        self,
        session_id: str,
        stem_name: str,
        output_path: Path,
        *,
        audio_format: str = "wav",
        auto_start: bool = True,
        timeout: float = 180.0,
    ) -> Path:
        """Download a separated stem audio file via GET /api/sessions/{id}/stems/{stem}/audio.{fmt}."""
        clean_id = (session_id or "").strip()
        clean_stem = (stem_name or "").strip()
        if not clean_id or not clean_stem:
            raise AceMusicError("session_id and stem_name must be non-empty strings.")
        fmt = (audio_format or "wav").strip().lower()
        if fmt not in SUPPORTED_AUDIO_FORMATS:
            raise AceMusicError(f"Unsupported audio format '{audio_format}'. Choose mp3, flac, wav, or ogg.")
        self.ensure_ready(auto_start=auto_start)
        dest = Path(output_path).expanduser().resolve()
        dest.parent.mkdir(parents=True, exist_ok=True)
        quoted_id = urllib.parse.quote(clean_id, safe="")
        quoted_stem = urllib.parse.quote(clean_stem, safe="")
        data = self._http_bytes(f"/api/sessions/{quoted_id}/stems/{quoted_stem}/audio.{fmt}", timeout=timeout)
        dest.write_bytes(data)
        return dest

    def save_stems_mix(
        self,
        session_id: str,
        tracks: list[dict[str, Any]],
        *,
        auto_start: bool = True,
        timeout: float = 120.0,
    ) -> dict[str, Any]:
        """Save a custom stem volume mix via POST /api/sessions/{id}/stems/save."""
        clean_id = (session_id or "").strip()
        if not clean_id:
            raise AceMusicError("session_id must be a non-empty string.")
        self.ensure_ready(auto_start=auto_start)
        quoted_id = urllib.parse.quote(clean_id, safe="")
        return self._http_json(
            "POST",
            f"/api/sessions/{quoted_id}/stems/save",
            {"tracks": tracks},
            timeout=timeout,
        )

    def upload_audio(
        self,
        audio_path: Path,
        *,
        timeout: float = 120.0,
        auto_start: bool = True,
    ) -> dict[str, Any]:
        """Upload a local reference audio file via POST /api/library/upload."""
        src_path = Path(audio_path).expanduser().resolve()
        if not src_path.is_file():
            raise AceMusicError(f"Audio file not found: {src_path}")
        ext = src_path.suffix.lower()
        if ext not in ALLOWED_UPLOAD_AUDIO_EXTS:
            allowed = ", ".join(sorted(ALLOWED_UPLOAD_AUDIO_EXTS))
            raise AceMusicError(
                f"Unsupported audio file extension '{ext or '(none)'}'. Supported: {allowed}."
            )
        file_size = src_path.stat().st_size
        if file_size > MAX_UPLOAD_AUDIO_BYTES:
            raise AceMusicError(
                f"Audio file is too large ({file_size} bytes; max {MAX_UPLOAD_AUDIO_BYTES} bytes)."
            )

        self.ensure_ready(auto_start=auto_start)
        payload = src_path.read_bytes()
        safe_filename = self._sanitize_header_filename(src_path.name)
        url = f"{self.resolve_host()}/api/library/upload"
        req = urllib.request.Request(
            url,
            data=payload,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/octet-stream",
                "X-Filename": safe_filename,
            },
            method="POST",
        )
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                data = json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            try:
                detail = exc.read().decode("utf-8", errors="replace")
            finally:
                exc.close()
            raise AceMusicError(f"HTTP {exc.code} on POST /api/library/upload: {detail}") from exc
        except urllib.error.URLError as exc:
            raise AceMusicError(f"Cannot reach ACE Music service at {url}: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise AceMusicError(f"Invalid JSON from POST /api/library/upload: {exc}") from exc

        if not isinstance(data, dict):
            raise AceMusicError(f"Unexpected upload response type: {type(data).__name__}")
        session_id = str(data.get("session_id") or data.get("id") or "").strip()
        if not session_id:
            raise AceMusicError(f"Upload response missing session_id/id: {data}")
        normalized = dict(data)
        normalized["session_id"] = session_id
        return normalized

    def sheetsage2_status(self, folder: str | None = None) -> dict[str, Any]:
        """Check or configure SheetSage2 via `acemusic sheetsage2 [folder] --json`."""
        clean_folder = folder.strip() if isinstance(folder, str) else ""
        if clean_folder.startswith("-"):
            return {
                "available": False,
                "configured_dir": "",
                "message": f"Invalid SheetSage2 folder path (cannot start with '-'): {clean_folder}",
                "raw": {},
            }
        if not self.detect_binary():
            return {
                "available": False,
                "configured_dir": str(clean_folder),
                "message": "acemusic binary not found. Run deploy/setup first.",
                "raw": {},
            }

        args = ["sheetsage2", *([clean_folder] if clean_folder else []), "--json"]
        try:
            res = self.run_native(args, capture=True, check=False, timeout=15.0)
        except subprocess.TimeoutExpired:
            return {
                "available": False,
                "configured_dir": str(clean_folder),
                "message": "Timed out checking SheetSage2 status after 15s.",
                "raw": {},
            }
        except (AceMusicError, OSError) as exc:
            return {
                "available": False,
                "configured_dir": str(clean_folder),
                "message": str(exc),
                "raw": {},
            }

        stdout = (res.stdout or "").strip()
        stderr = (res.stderr or "").strip()
        raw: dict[str, Any] = {}
        if stdout:
            try:
                parsed = json.loads(stdout)
                if isinstance(parsed, dict):
                    raw = parsed
            except json.JSONDecodeError:
                raw = {}

        if "available" in raw:
            available = bool(raw.get("available"))
        elif "ready" in raw:
            available = bool(raw.get("ready"))
        elif "configured" in raw:
            available = bool(raw.get("configured"))
        else:
            available = bool(res.returncode == 0 and raw and not raw.get("error"))

        configured_dir = str(
            raw.get("configured_dir")
            or raw.get("dir")
            or raw.get("folder")
            or raw.get("path")
            or (folder or "")
        )
        message = str(
            raw.get("message")
            or raw.get("error")
            or raw.get("status")
            or stderr
            or stdout
            or ("SheetSage2 available" if available else "SheetSage2 unavailable")
        )
        return {
            "available": available,
            "configured_dir": configured_dir,
            "message": message,
            "raw": raw,
        }

    def transcribe_audio_to_abc(
        self,
        audio_path: Path,
        *,
        timeout: float = 600.0,
        auto_start: bool = True,
    ) -> dict[str, Any]:
        """Upload an audio file and transcribe its lead melody to ABC notation via SheetSage2."""
        src_path = Path(audio_path).expanduser().resolve()
        uploaded = self.upload_audio(src_path, auto_start=auto_start)
        session_id = uploaded["session_id"]
        quoted_id = urllib.parse.quote(session_id, safe="")
        try:
            data = self._http_json(
                "POST",
                f"/api/sessions/{quoted_id}/score",
                {},
                timeout=timeout,
            )
        except AceMusicError as exc:
            msg_low = str(exc).lower()
            if any(
                tok in msg_low
                for tok in (
                    "sheetsage",
                    "not configured",
                    "not installed",
                    "not available",
                    "unavailable",
                    "http 501",
                    "http 503",
                )
            ):
                raise AceMusicError(
                    f"SheetSage2 melody transcription is unavailable ({exc}). "
                    "Configure SheetSage2 first via `acemusic sheetsage2 <folder>`."
                ) from exc
            raise

        abc_text = str(data.get("abc") or "")
        if not abc_text.strip():
            raise AceMusicError(
                "SheetSage2 melody transcription returned an empty ABC score. "
                "Configure SheetSage2 first via `acemusic sheetsage2 <folder>`."
            )

        return {
            "session_id": session_id,
            "abc": abc_text,
            "seconds": float(data.get("seconds") or 0.0),
            "source": str(data.get("source") or "sheetsage2"),
            "filename": src_path.name,
        }
