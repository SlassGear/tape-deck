"""Cross-platform local deployment management and HTTP API client for ACE-Music-V1-Flash."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .constants import (
    DEFAULT_MODEL_REPO,
    DEFAULT_PORT,
    DEFAULT_RELEASE_BASE,
    PYPI_MIRRORS,
    default_studio_home,
)


def is_windows() -> bool:
    return sys.platform == "win32" or platform.system() == "Windows"


def binary_name() -> str:
    return "acemusic.exe" if is_windows() else "acemusic"


def _is_gui_worker_env() -> bool:
    return os.environ.get("ACE_MUSIC_GUI_WORKER", "").lower() in ("1", "true", "yes")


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
            env_root = os.environ.get("ACE_STUDIO_ROOT") or os.environ.get("ACE_MUSIC_STUDIO_HOME")
            if env_root:
                root = Path(env_root).expanduser().resolve()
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
            self.models_dir,
            self.outputs_dir,
            self.library_dir,
            self.tracks_dir,
            self.showcase_dir,
            self.review_dir,
            self.configs_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)


class AceMusicError(RuntimeError):
    """Raised when an ACE Music deployment or generation operation fails."""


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
        self._starting: bool = False
        self._start_done = threading.Event()
        self._start_done.set()
        self._shutdown_requested = threading.Event()
        self._start_proc: subprocess.Popen[Any] | None = None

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
        for pat in patterns:
            for cand in sorted(self.paths.runtime_dir.glob(pat)):
                if cand.is_file():
                    return cand

        local_venv = (
            self.paths.root / ".venv" / "Scripts" / "python.exe"
            if is_windows()
            else self.paths.root / ".venv" / "bin" / "python"
        )
        if local_venv.is_file():
            return local_venv
        return None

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

    def build_env(self, extra: dict[str, str] | None = None) -> dict[str, str]:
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
        env["ACEMUSIC_MODEL_REPOSITORY"] = env.get(
            "ACEMUSIC_MODEL_REPOSITORY", DEFAULT_MODEL_REPO
        )
        if not is_windows() and not shutil.which("nvcc") and "VLLM_USE_FLASHINFER_SAMPLER" not in env:
            env["VLLM_USE_FLASHINFER_SAMPLER"] = "0"
        runtime_py = self.detect_runtime_python()
        if runtime_py is not None and "ACEMUSIC_PYTHON" not in env:
            env["ACEMUSIC_PYTHON"] = str(runtime_py)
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
        """Download and checksum-verify the official prebuilt acemusic binary (Linux/Windows/macOS)."""
        if self.paths.acemusic_bin.is_file() and not force:
            return self.paths.acemusic_bin

        system = platform.system()
        machine = platform.machine().lower()
        if system == "Linux" and machine in ("x86_64", "amd64"):
            asset = "acemusic-linux-x86_64.tar.gz"
            inner_bin = "acemusic"
        elif system == "Windows" and machine in ("amd64", "x86_64"):
            asset = "acemusic-windows-amd64.zip"
            inner_bin = "acemusic.exe"
        elif system == "Darwin" and machine in ("arm64", "aarch64"):
            asset = "acemusic-darwin-arm64.tar.gz"
            inner_bin = "acemusic"
        else:
            raise AceMusicError(f"No prebuilt acemusic archive for {system} {machine}.")

        base_url = os.environ.get("ACEMUSIC_RELEASE_BASE_URL", DEFAULT_RELEASE_BASE).rstrip("/")
        with tempfile.TemporaryDirectory(prefix="acemusic-dl-") as tmpdir:
            tmp_path = Path(tmpdir)
            archive_path = tmp_path / asset
            sha_path = tmp_path / f"{asset}.sha256"

            for filename, dest in ((asset, archive_path), (f"{asset}.sha256", sha_path)):
                url = f"{base_url}/{filename}"
                msg = f"Downloading {filename} ..."
                if progress_cb:
                    progress_cb(msg)
                else:
                    print(f"[deploy] {msg}", file=sys.stderr, flush=True)
                urllib.request.urlretrieve(url, dest)

            expected = sha_path.read_text(encoding="utf-8").strip().split()[0]
            digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()
            if digest != expected:
                raise AceMusicError(
                    f"Checksum mismatch for {asset}: expected {expected}, got {digest}"
                )

            tmp_bin = self.paths.bin_dir / f".{inner_bin}.tmp"
            if asset.endswith(".zip"):
                with zipfile.ZipFile(archive_path, "r") as zf:
                    member_name = next(
                        (n for n in zf.namelist() if Path(n).name.lower() == inner_bin.lower()),
                        None,
                    )
                    if not member_name:
                        raise AceMusicError(f"Archive missing {inner_bin}")
                    tmp_bin.write_bytes(zf.read(member_name))
            else:
                with tarfile.open(archive_path, "r:gz") as tf:
                    member = tf.getmember(inner_bin)
                    extracted = tf.extractfile(member)
                    if extracted is None:
                        raise AceMusicError(f"Archive missing {inner_bin}")
                    tmp_bin.write_bytes(extracted.read())
                tmp_bin.chmod(0o755)
            tmp_bin.replace(self.paths.acemusic_bin)

        msg = f"Installed {self.paths.acemusic_bin}"
        if progress_cb:
            progress_cb(msg)
        else:
            print(f"[deploy] {msg}", file=sys.stderr, flush=True)
        return self.paths.acemusic_bin

    def run_native(
        self,
        args: list[str],
        *,
        capture: bool = False,
        check: bool = True,
        extra_env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        binary = self._ensure_binary()
        cmd = [str(binary), *args]
        kwargs: dict[str, Any] = windows_no_window_kwargs(force=capture)
        if _is_gui_worker_env():
            kwargs["stdin"] = subprocess.DEVNULL
        if capture:
            kwargs["encoding"] = "utf-8"
            kwargs["errors"] = "replace"
        return subprocess.run(
            cmd,
            env=self.build_env(extra_env),
            text=True,
            capture_output=capture,
            check=check,
            **kwargs,
        )

    def setup_runtime(
        self,
        with_drafter: bool = False,
        pypi_mirror: str = "default",
        progress_cb: Callable[[str], None] | None = None,
    ) -> None:
        args = ["setup"]
        if with_drafter:
            args.append("--with-drafter")
        extra_env: dict[str, str] = {"UV_HTTP_TIMEOUT": "300"}
        mirror_url = PYPI_MIRRORS.get(pypi_mirror, pypi_mirror if pypi_mirror.startswith("http") else "")
        if mirror_url:
            extra_env["UV_DEFAULT_INDEX"] = mirror_url
        msg = "Preparing Python + GPU runtime via `acemusic setup` ..."
        if progress_cb:
            progress_cb(msg)
        else:
            print(f"[deploy] {msg}", file=sys.stderr, flush=True)

        # If mirror is set and project already unpacked, uv pip install can directly leverage mirror
        try:
            self.run_native(args, capture=False, check=True, extra_env=extra_env)
        except subprocess.CalledProcessError:
            if not mirror_url:
                raise
            # Fallback: install project extras directly from selected PyPI mirror
            uv_bin = self.paths.runtime_dir / "tools" / ("uv.exe" if is_windows() else "uv")
            proj_dirs = sorted(self.paths.runtime_dir.glob("*/project"))
            py_exe = self.detect_runtime_python()
            if uv_bin.is_file() and proj_dirs and py_exe:
                extras = "[vllm]" if is_windows() else "[pytorch,vllm]"
                if progress_cb:
                    progress_cb(f"Retrying dependency install via mirror {mirror_url} ...")
                uv_kwargs: dict[str, Any] = windows_no_window_kwargs(force=False)
                if _is_gui_worker_env():
                    uv_kwargs["stdin"] = subprocess.DEVNULL
                subprocess.run(
                    [
                        str(uv_bin),
                        "pip",
                        "install",
                        "--python",
                        str(py_exe),
                        "--index-url",
                        mirror_url,
                        f"{proj_dirs[0]}{extras}",
                    ],
                    env=self.build_env(extra_env),
                    check=True,
                    **uv_kwargs,
                )
            else:
                raise

    def download_models(
        self,
        source: str = "huggingface",
        precision: str | None = None,
        dry_run: bool = False,
        progress_cb: Callable[[str], None] | None = None,
    ) -> None:
        args = [
            "download",
            "--models",
            str(self.paths.models_dir),
            "--source",
            source,
        ]
        if precision:
            args.extend(["--precision", precision])
        if dry_run:
            args.append("--dry-run")
        msg = f"Downloading {DEFAULT_MODEL_REPO} ({source}) into {self.paths.models_dir} ..."
        if progress_cb:
            progress_cb(msg)
        else:
            print(f"[deploy] {msg}", file=sys.stderr, flush=True)
        self.run_native(args, capture=False, check=True)

    def hardware_info(self) -> dict[str, Any]:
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
        res = self.run_native(["hardware", "--json"], capture=True, check=True)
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
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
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
        return {
            "platform": platform.system().lower(),
            "arch": platform.machine().lower(),
            "home_dir": str(self.paths.root),
            "binary_path": str(bin_path) if bin_path else None,
            "binary_ready": bin_path is not None,
            "runtime_python": str(py_path) if py_path else None,
            "runtime_ready": py_path is not None,
            "models": models,
            "models_ready": models["ready"],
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

    def start_service(
        self,
        *,
        precision: str | None = None,
        staged: bool = False,
        port: int | None = None,
        extra_env: dict[str, str] | None = None,
        managed: bool = True,
    ) -> dict[str, Any]:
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
        if precision:
            args.extend(["--precision", precision])
        if staged:
            args.append("--staged")

        with self._service_lock:
            self._shutdown_requested.clear()
            self._starting = True
            self._start_done.clear()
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
                    f"ACE Music binary not found at {self.paths.acemusic_bin}. Run `acemusic-cli deploy` first."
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
        audio_format: str | None = None,
        auto_start: bool = True,
        save_metadata: bool = True,
        progress_cb: Callable[[str], None] | None = None,
        event_cb: Callable[[dict[str, Any]], None] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> GenerationResult:
        """Generate a song via the local HTTP API and save audio + optional metadata."""
        self.ensure_ready(auto_start=auto_start)

        output_path = output_path.expanduser().resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)

        fmt = (audio_format or output_path.suffix.lstrip(".") or "mp3").lower()
        if fmt not in ("mp3", "flac", "wav"):
            raise AceMusicError(f"Unsupported audio format '{fmt}'. Choose mp3, flac, or wav.")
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

        t0 = time.monotonic()
        created = self._http_json("POST", "/api/sessions", payload, timeout=30.0)
        session_id = created["id"]
        actual_seed = created.get("options", {}).get("seed", seed)

        if progress_cb:
            progress_cb(f"session {session_id[:8]} created (seed={actual_seed})")
        if event_cb:
            event_cb({"stage": "created", "session_id": session_id, "seed": actual_seed})

        seen_seq = 0
        plan: dict[str, Any] = {}
        score_abc: str | None = None
        last_audio_end = 0
        sample_rate = 48000
        status = created.get("status", "running")
        last_reported_sec = -1.0
        enoent_retries = 0
        queued_notified = False

        while True:
            if cancel_event is not None and cancel_event.is_set():
                try:
                    self._http_json("POST", f"/api/sessions/{session_id}/stop", {}, timeout=10.0)
                except Exception:
                    pass
                raise AceMusicError("Generation cancelled by user")

            try:
                page = self._http_json(
                    "GET",
                    f"/api/sessions/{session_id}/events?since={seen_seq}&progress=1",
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
                            if progress_cb:
                                progress_cb("queued on GPU, waiting for previous track ...")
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
            for ev in events:
                seen_seq = max(seen_seq, int(ev.get("seq", seen_seq)))
                etype = ev.get("event")
                if etype == "status" and "seed" in ev and actual_seed is None:
                    actual_seed = ev["seed"]
                elif etype == "metadata" and isinstance(ev.get("metadata"), dict):
                    plan = ev["metadata"]
                    if progress_cb:
                        progress_cb(
                            f"plan: {plan.get('bpm', '?')} BPM | {plan.get('keyscale', '?')} | "
                            f"{plan.get('timesignature', '?')}/4 | target={plan.get('duration', '?')}s"
                        )
                    if event_cb:
                        event_cb({"stage": "plan", "plan": plan})
                elif etype in ("abc", "abc_final") and ev.get("text"):
                    score_abc = ev.get("text")
                elif etype == "audio":
                    last_audio_end = max(last_audio_end, int(ev.get("end", 0)))
                    sample_rate = int(ev.get("sample_rate", sample_rate))
                    audio_sec = last_audio_end / sample_rate
                    if event_cb:
                        target_dur = float(plan.get("duration") or duration or 30)
                        event_cb(
                            {
                                "stage": "audio",
                                "rendered_seconds": round(audio_sec, 1),
                                "target_seconds": round(target_dur, 1),
                            }
                        )
                    if progress_cb and audio_sec - last_reported_sec >= 5.0:
                        last_reported_sec = audio_sec
                        progress_cb(f"rendered {audio_sec:.1f}s audio ...")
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
                audio_bytes = self._http_bytes(f"/api/sessions/{session_id}/{fmt}", timeout=180.0)
                break
            except AceMusicError as exc:
                msg_low = str(exc).lower()
                if attempt < 3 and ("os error 2" in msg_low or "no such file or directory" in msg_low):
                    time.sleep(0.3)
                    continue
                raise
        assert audio_bytes is not None
        output_path.write_bytes(audio_bytes)
        elapsed = time.monotonic() - t0
        actual_duration = (last_audio_end / sample_rate) if last_audio_end > 0 else None

        score_path: Path | None = None
        if score_abc:
            score_path = output_path.with_suffix(".abc")
            score_path.write_text(score_abc, encoding="utf-8")

        metadata_path: Path | None = None
        result = GenerationResult(
            session_id=session_id,
            output_path=output_path,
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
            metadata_path = output_path.with_suffix(".meta.json")
            result.metadata_path = metadata_path
            metadata_path.write_text(
                json.dumps(result.to_dict(), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

        if progress_cb:
            dur_str = f"{actual_duration:.1f}s" if actual_duration else "done"
            progress_cb(f"saved {output_path.name} ({dur_str} audio in {elapsed:.1f}s)")

        return result
