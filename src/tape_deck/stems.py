"""HTDemucs 4-stem & 6-stem model manager and local ffmpeg stem mixer."""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import os
import platform
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

from .client import is_windows, windows_no_window_kwargs

AUDIOCPP_PIN = "b677fc9b7517"

AUDIOCPP_SERVER_ASSETS: dict[str, str] = {
    "linux-x64": (
        "https://github.com/ACE-Music/ACE-Music-V1-Flash/releases/download/v0.4.1/"
        "audio-cpu-linux-x64-7e7c8158bb5e3a9d27f680afb3d91c1763e9e567313559a90ee8417d178f55db.gz"
    ),
    "windows-x64": (
        "https://github.com/ACE-Music/ACE-Music-V1-Flash/releases/download/v0.4.1/"
        "audio-cpu-windows-x64-e26941bde42c3509bab8493a0a5db1a8609106ec328655b92abad1a3fbbaf0b4.gz"
    ),
    "darwin-arm64": (
        "https://github.com/ACE-Music/ACE-Music-V1-Flash/releases/download/v0.4.1/"
        "audio-metal-arm64-e879cd511f6be7ff703903ce0aac9c862996f6560c7e4bc7b1bc20388ea24e02.gz"
    ),
}

# Verified SHA-256 checksums of the decompressed audiocpp_server executables
# (matching the 64-hex digest embedded in each release asset filename).
AUDIOCPP_SERVER_SHA256: dict[str, str] = {
    "linux-x64": "7e7c8158bb5e3a9d27f680afb3d91c1763e9e567313559a90ee8417d178f55db",
    "windows-x64": "e26941bde42c3509bab8493a0a5db1a8609106ec328655b92abad1a3fbbaf0b4",
    "darwin-arm64": "e879cd511f6be7ff703903ce0aac9c862996f6560c7e4bc7b1bc20388ea24e02",
}

MAX_AUDIOCPP_BINARY_BYTES = 256 * 1024 * 1024
_ASSET_SHA256_RE = re.compile(r"-([0-9a-fA-F]{64})\.gz$")

STEM_MODELS: dict[str, dict[str, Any]] = {
    "htdemucs": {
        "family": "htdemucs",
        "stems": ["drums", "bass", "other", "vocals"],
        "size_bytes": 61940768,
        "license": "MIT (Meta Demucs)",
        "filename": "htdemucs-q8_0.gguf",
        "sha256": "b0f532ac6e5f373aeb11fa0df73253251e133832d9c8b9942dc58f50bc5b4388",
        "url": (
            "https://huggingface.co/audio-cpp/audio.cpp-gguf/resolve/"
            "6cfb9fb92f11caa4c99665eff95f9ed44daad818/HTDemucs-GGUF/htdemucs-q8_0.gguf"
        ),
    },
    "htdemucs-6s": {
        "family": "htdemucs_6stems",
        "stems": ["drums", "bass", "other", "vocals", "guitar", "piano"],
        "size_bytes": 42477600,
        "license": "MIT (Meta Demucs)",
        "filename": "htdemucs-6stems-q8_0.gguf",
        "sha256": "71f3d65681a25c28fbf6278fee579f810312eae47d3b26eb04bcd77c77934c0d",
        "url": (
            "https://huggingface.co/audio-cpp/audio.cpp-gguf/resolve/"
            "6cfb9fb92f11caa4c99665eff95f9ed44daad818/HTDemucs-6stems-GGUF/htdemucs-6stems-q8_0.gguf"
        ),
    },
}

SUPPORTED_MIX_FORMATS: tuple[str, ...] = ("mp3", "flac", "wav", "ogg")
_CHUNK_SIZE = 256 * 1024
_HF_ORIGIN = "https://huggingface.co/"
_HF_MIRROR_ORIGIN = "https://hf-mirror.com/"


def audiocpp_server_path() -> Path:
    """Return the canonical audiocpp_server binary path matching upstream acemusic."""
    binary = "audiocpp_server.exe" if is_windows() else "audiocpp_server"
    if not is_windows() and platform.system() != "Darwin":
        xdg = os.environ.get("XDG_DATA_HOME", "").strip()
        data_home = Path(xdg).expanduser() if xdg else (Path.home() / ".local" / "share")
    else:
        data_home = Path.home() / ".local" / "share"
    return data_home / "acemusic" / "audiocpp" / AUDIOCPP_PIN / binary


def _resolve_engine_path() -> Path | None:
    """Locate an installed audiocpp_server via env override or canonical path."""
    override = os.environ.get("ACEMUSIC_AUDIOCPP_SERVER", "").strip()
    if override:
        candidate = Path(override).expanduser()
        if candidate.is_file():
            return candidate
    canonical = audiocpp_server_path()
    if canonical.is_file():
        return canonical
    return None


def _current_platform_key() -> str:
    system = platform.system()
    machine = platform.machine().lower()
    if system == "Linux" and machine in ("x86_64", "amd64"):
        return "linux-x64"
    if system == "Windows" and machine in ("amd64", "x86_64"):
        return "windows-x64"
    if system == "Darwin" and machine in ("arm64", "aarch64"):
        return "darwin-arm64"
    raise RuntimeError(
        f"No prebuilt audiocpp_server binary available for {system} {machine}."
    )


def _audiocpp_backend() -> str:
    return "metal" if platform.system() == "Darwin" else "cpu"


def _is_model_installed(audio_cpp_dir: Path, model_id: str) -> bool:
    recipe_path = audio_cpp_dir / f"{model_id}.json"
    if not recipe_path.is_file():
        return False
    try:
        recipe = json.loads(recipe_path.read_text(encoding="utf-8"))
    except Exception:
        return False
    if not isinstance(recipe, dict):
        return False
    rel_path = recipe.get("path")
    if not isinstance(rel_path, str) or not rel_path.strip():
        return False
    gguf_path = Path(rel_path)
    if not gguf_path.is_absolute():
        gguf_path = audio_cpp_dir / gguf_path
    return gguf_path.is_file()


def get_stems_install_status(models_dir: Path) -> dict[str, Any]:
    """Inspect whether audiocpp_server and HTDemucs stem models are installed."""
    root = Path(models_dir)
    audio_cpp_dir = root / "audio.cpp"

    engine_path = _resolve_engine_path()
    installed_models: list[str] = []
    catalog: list[dict[str, Any]] = []

    for model_id, meta in STEM_MODELS.items():
        installed = _is_model_installed(audio_cpp_dir, model_id)
        if installed:
            installed_models.append(model_id)
        catalog.append(
            {
                "id": model_id,
                "family": meta["family"],
                "stems": list(meta["stems"]),
                "size_mb": round(meta["size_bytes"] / (1024 * 1024), 1),
                "license": meta["license"],
                "installed": installed,
            }
        )

    return {
        "engine_installed": engine_path is not None,
        "engine_path": str(engine_path) if engine_path is not None else None,
        "installed_models": installed_models,
        "catalog": catalog,
    }


def _sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(_CHUNK_SIZE)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def _download_url_to_file(url: str, dest: Path, *, timeout: float = 300.0) -> str:
    """Download URL to `dest` while computing and returning its SHA-256 hex digest."""
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "tape-deck-stems/1.0"},
        method="GET",
    )
    hasher = hashlib.sha256()
    with urllib.request.urlopen(req, timeout=timeout) as resp, dest.open("wb") as fh:
        while True:
            chunk = resp.read(_CHUNK_SIZE)
            if not chunk:
                break
            fh.write(chunk)
            hasher.update(chunk)
    return hasher.hexdigest()


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    ) as tf:
        tmp_path = Path(tf.name)
        json.dump(payload, tf, indent=2)
        tf.write("\n")
    try:
        tmp_path.replace(path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def _expected_audiocpp_sha256(plat_key: str, asset_url: str) -> str:
    expected = AUDIOCPP_SERVER_SHA256.get(plat_key, "").strip().lower()
    if expected:
        return expected
    m = _ASSET_SHA256_RE.search(asset_url)
    if m:
        return m.group(1).lower()
    raise RuntimeError(f"Missing expected SHA-256 checksum for audiocpp_server ({plat_key}).")


def _ensure_audiocpp_server(
    progress_cb: Callable[[str], None] | None = None,
) -> Path:
    """Ensure audiocpp_server binary (and build.json) are installed locally."""
    existing = _resolve_engine_path()
    if existing is not None:
        canonical = audiocpp_server_path()
        if existing == canonical:
            build_json = canonical.parent / "build.json"
            if not build_json.is_file():
                _write_json_atomic(
                    build_json,
                    {
                        "backend": _audiocpp_backend(),
                        "families": "htdemucs,htdemucs_6stems",
                    },
                )
        return existing

    plat_key = _current_platform_key()
    asset_url = AUDIOCPP_SERVER_ASSETS[plat_key]
    expected_sha256 = _expected_audiocpp_sha256(plat_key, asset_url)
    dest = audiocpp_server_path()
    dest.parent.mkdir(parents=True, exist_ok=True)

    if progress_cb:
        progress_cb(f"Downloading audiocpp_server ({plat_key}) ...")

    tmp_gz: Path | None = None
    tmp_bin: Path | None = None

    try:
        with tempfile.NamedTemporaryFile(
            dir=dest.parent,
            prefix=".audiocpp_server.",
            suffix=".gz.tmp",
            delete=False,
        ) as gz_tf:
            tmp_gz = Path(gz_tf.name)

        with tempfile.NamedTemporaryFile(
            dir=dest.parent,
            prefix=".audiocpp_server.",
            suffix=".bin.tmp",
            delete=False,
        ) as bin_tf:
            tmp_bin = Path(bin_tf.name)

        _download_url_to_file(asset_url, tmp_gz)

        bin_hasher = hashlib.sha256()
        total_written = 0
        with gzip.open(tmp_gz, "rb") as gz_in, tmp_bin.open("wb") as out_fh:
            while True:
                chunk = gz_in.read(_CHUNK_SIZE)
                if not chunk:
                    break
                total_written += len(chunk)
                if total_written > MAX_AUDIOCPP_BINARY_BYTES:
                    raise RuntimeError(
                        f"Decompressed audiocpp_server exceeds maximum allowed size "
                        f"({MAX_AUDIOCPP_BINARY_BYTES} bytes)."
                    )
                out_fh.write(chunk)
                bin_hasher.update(chunk)

        actual_sha256 = bin_hasher.hexdigest().lower()
        if actual_sha256 != expected_sha256:
            raise RuntimeError(
                f"SHA-256 mismatch for audiocpp_server ({plat_key}): "
                f"expected {expected_sha256}, got {actual_sha256}"
            )

        if not is_windows():
            tmp_bin.chmod(0o755)
        tmp_bin.replace(dest)
    finally:
        if tmp_gz is not None and tmp_gz.exists():
            tmp_gz.unlink(missing_ok=True)
        if tmp_bin is not None and tmp_bin.exists():
            tmp_bin.unlink(missing_ok=True)

    _write_json_atomic(
        dest.parent / "build.json",
        {
            "backend": _audiocpp_backend(),
            "families": "htdemucs,htdemucs_6stems",
        },
    )

    if progress_cb:
        progress_cb(f"Installed audiocpp_server at {dest}")
    return dest


def _candidate_model_urls(base_url: str, source: str) -> list[str]:
    mirror_url = (
        base_url.replace(_HF_ORIGIN, _HF_MIRROR_ORIGIN, 1)
        if base_url.startswith(_HF_ORIGIN)
        else base_url
    )
    if source.strip().lower() in ("modelscope", "hf-mirror", "mirror"):
        return [mirror_url, base_url] if mirror_url != base_url else [base_url]
    return [base_url, mirror_url] if mirror_url != base_url else [base_url]


def install_stem_model(
    models_dir: Path,
    model_id: str = "htdemucs-6s",
    *,
    source: str = "huggingface",
    progress_cb: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Install audiocpp_server (if missing), verify & install HTDemucs GGUF + recipe."""
    if model_id not in STEM_MODELS:
        raise ValueError(
            f"Unknown stem model {model_id!r}. Supported models: {', '.join(STEM_MODELS)}."
        )

    meta = STEM_MODELS[model_id]
    root = Path(models_dir)
    audio_cpp_dir = root / "audio.cpp"
    audio_cpp_dir.mkdir(parents=True, exist_ok=True)

    _ensure_audiocpp_server(progress_cb=progress_cb)

    filename = str(meta["filename"])
    expected_sha256 = str(meta["sha256"]).lower()
    gguf_dest = audio_cpp_dir / filename

    need_download = True
    if gguf_dest.is_file():
        if _sha256_file(gguf_dest).lower() == expected_sha256:
            need_download = False

    if need_download:
        urls = _candidate_model_urls(str(meta["url"]), source)
        last_error: Exception | None = None
        downloaded = False

        for idx, url in enumerate(urls):
            if progress_cb:
                label = "mirror" if _HF_MIRROR_ORIGIN in url else "primary"
                progress_cb(f"Downloading {filename} ({label}) ...")

            with tempfile.NamedTemporaryFile(
                dir=audio_cpp_dir,
                prefix=f".{filename}.",
                suffix=".tmp",
                delete=False,
            ) as tf:
                tmp_gguf = Path(tf.name)

            try:
                actual_sha256 = _download_url_to_file(url, tmp_gguf).lower()
                if actual_sha256 != expected_sha256:
                    raise RuntimeError(
                        f"SHA-256 mismatch for {filename}: "
                        f"expected {expected_sha256}, got {actual_sha256}"
                    )
                tmp_gguf.replace(gguf_dest)
                downloaded = True
                break
            except (urllib.error.URLError, OSError, TimeoutError) as exc:
                last_error = exc
                if idx + 1 < len(urls) and progress_cb:
                    progress_cb(f"Download failed ({exc}); retrying via fallback mirror ...")
            finally:
                if tmp_gguf.exists():
                    tmp_gguf.unlink(missing_ok=True)

        if not downloaded:
            raise RuntimeError(
                f"Failed to download stem model {model_id} ({filename}): {last_error}"
            ) from last_error

    recipe_payload = {
        "family": meta["family"],
        "kind": "sep",
        "backend": _audiocpp_backend(),
        "path": filename,
        "license": meta["license"],
    }
    _write_json_atomic(audio_cpp_dir / f"{model_id}.json", recipe_payload)

    if progress_cb:
        progress_cb(f"Installed stem model {model_id}")

    return get_stems_install_status(root)


def mix_stems_ffmpeg(
    stem_files: list[tuple[Path, float]],
    output_path: Path,
    *,
    audio_format: str = "mp3",
) -> Path:
    """Mix local stem audio files with per-stem volume gains (0.0..2.0) via ffmpeg.

    Stems with ``volume <= 0.001`` are treated as muted and skipped.
    Supports solo (1 active stem) as well as multi-stem mixes into mp3/flac/wav/ogg.
    """
    fmt = audio_format.strip().lower().lstrip(".")
    if fmt not in SUPPORTED_MIX_FORMATS:
        raise ValueError(
            f"Unsupported audio format {audio_format!r}. "
            f"Supported formats: {', '.join(SUPPORTED_MIX_FORMATS)}."
        )

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError(
            "ffmpeg is required to mix stem audio files, but was not found on PATH. "
            "Install ffmpeg and try again."
        )

    active: list[tuple[Path, float]] = []
    for raw_path, raw_vol in stem_files:
        vol = float(raw_vol)
        if not math.isfinite(vol) or vol < 0.0 or vol > 2.0:
            raise ValueError(f"Invalid stem volume {raw_vol!r}; expected finite value in 0.0..2.0.")
        if vol <= 0.001:
            continue
        stem_path = Path(raw_path)
        if not stem_path.is_file():
            raise FileNotFoundError(f"Stem audio file not found: {stem_path}")
        active.append((stem_path, vol))

    if not active:
        raise ValueError("At least one unmuted stem (volume > 0.001) is required to mix.")

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    cmd: list[str] = [ffmpeg, "-y", "-v", "error"]
    for stem_path, _ in active:
        cmd.extend(["-i", str(stem_path)])

    if len(active) == 1:
        _, vol = active[0]
        filter_complex = f"[0:a]volume={vol:.4f},alimiter=limit=0.95:level=false[out]"
    else:
        chains: list[str] = []
        labels: list[str] = []
        for idx, (_, vol) in enumerate(active):
            label = f"[s{idx}]"
            chains.append(f"[{idx}:a]volume={vol:.4f}{label}")
            labels.append(label)
        mix_chain = (
            f"{''.join(labels)}amix=inputs={len(active)}:normalize=0,"
            f"alimiter=limit=0.95:level=false[out]"
        )
        chains.append(mix_chain)
        filter_complex = ";".join(chains)

    cmd.extend(["-filter_complex", filter_complex, "-map", "[out]"])

    if fmt == "mp3":
        cmd.extend(["-codec:a", "libmp3lame", "-b:a", "320k"])
    elif fmt == "flac":
        cmd.extend(["-codec:a", "flac"])
    elif fmt == "wav":
        cmd.extend(["-codec:a", "pcm_s16le"])
    elif fmt == "ogg":
        cmd.extend(["-codec:a", "libvorbis", "-q:a", "6"])

    with tempfile.NamedTemporaryFile(
        dir=out.parent,
        prefix=f".{out.stem}.",
        suffix=f".tmp.{fmt}",
        delete=False,
    ) as tf:
        tmp_out = Path(tf.name)

    cmd.append(str(tmp_out))

    try:
        proc = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=300,
            **windows_no_window_kwargs(force=True),
        )
        if proc.returncode != 0 or not tmp_out.is_file():
            err = (proc.stderr or b"").decode("utf-8", errors="replace").strip()
            raise RuntimeError(
                f"ffmpeg failed to mix stems into {fmt}: "
                f"{err or f'exit code {proc.returncode}'}"
            )
        tmp_out.replace(out)
    finally:
        if tmp_out.exists():
            tmp_out.unlink(missing_ok=True)

    return out
