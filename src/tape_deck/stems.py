"""HTDemucs 4-stem & 6-stem model manager and local ffmpeg stem mixer."""

from __future__ import annotations

import gzip
import json
import math
import os
import platform
import shutil
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable

from . import kit_store
from .client import is_windows, windows_no_window_kwargs
from .data_folder import need_weights

AUDIOCPP_PIN = "b677fc9b7517"

# SHA-256 of the unpacked audiocpp_server; components.json pins the compressed download.
AUDIOCPP_SERVER_SHA256: dict[str, str] = {
    "Linux": "7e7c8158bb5e3a9d27f680afb3d91c1763e9e567313559a90ee8417d178f55db",
    "Windows": "e26941bde42c3509bab8493a0a5db1a8609106ec328655b92abad1a3fbbaf0b4",
}

MAX_AUDIOCPP_BINARY_BYTES = 256 * 1024 * 1024

STEM_MODELS: dict[str, dict[str, Any]] = {
    "htdemucs": {
        "family": "htdemucs",
        "stems": ["drums", "bass", "other", "vocals"],
        "size_bytes": 61940768,
        "license": "MIT (Meta Demucs)",
        "filename": "htdemucs-q8_0.gguf",
    },
    "htdemucs-6s": {
        "family": "htdemucs_6stems",
        "stems": ["drums", "bass", "other", "vocals", "guitar", "piano"],
        "size_bytes": 42477600,
        "license": "MIT (Meta Demucs)",
        "filename": "htdemucs-6stems-q8_0.gguf",
    },
}

SUPPORTED_MIX_FORMATS: tuple[str, ...] = ("mp3", "flac", "wav", "ogg")
_CHUNK_SIZE = 256 * 1024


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


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    text = json.dumps(payload, indent=2) + "\n"
    if kit_store.holds(path, text):
        return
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
        tf.write(text)
    try:
        tmp_path.replace(path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


@lru_cache(maxsize=4)
def _is_pinned_server(path: Path, _size: int, _modified: int) -> bool:
    return kit_store.sha256(path) == AUDIOCPP_SERVER_SHA256.get(platform.system())


def server_in_place() -> Path | None:
    """The program where the engine looks for it, when it is the pinned one or one the user named."""
    server = _resolve_engine_path()
    if server is None:
        return None
    info = server.stat()
    return server if server != audiocpp_server_path() or _is_pinned_server(server, info.st_size, info.st_mtime_ns) else None


def _write_build_json() -> None:
    # The engine reads what this build can do from here.
    build_json = audiocpp_server_path().parent / "build.json"
    if not build_json.is_file():
        _write_json_atomic(build_json, {"backend": _audiocpp_backend(), "families": "htdemucs,htdemucs_6stems"})


def _unpack_audiocpp_server(archive: Path) -> Path:
    """Unpack the checked download to where the engine looks for it. The kit cannot unpack a bare .gz."""
    expected, dest = AUDIOCPP_SERVER_SHA256[platform.system()], audiocpp_server_path()
    if dest.is_file() and kit_store.sha256(dest) == expected:
        _write_build_json()
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dest.parent, prefix=".audiocpp_server.", suffix=".tmp", delete=False) as out_fh:
        tmp_bin = Path(out_fh.name)
        written = 0
        with gzip.open(archive, "rb") as gz_in:
            while (chunk := gz_in.read(_CHUNK_SIZE)) and written <= MAX_AUDIOCPP_BINARY_BYTES:
                written += len(chunk)
                out_fh.write(chunk)
    try:
        if written > MAX_AUDIOCPP_BINARY_BYTES:
            raise RuntimeError(f"Decompressed audiocpp_server exceeds {MAX_AUDIOCPP_BINARY_BYTES} bytes.")
        actual = kit_store.sha256(tmp_bin)
        if actual != expected:
            raise RuntimeError(f"SHA-256 mismatch for audiocpp_server: expected {expected}, got {actual}")
        if not is_windows():
            tmp_bin.chmod(0o755)
        tmp_bin.replace(dest)
    finally:
        tmp_bin.unlink(missing_ok=True)
    _write_build_json()
    return dest


def finish_stem_model(models_dir: Path, model_id: str, files: dict[str, Path]) -> None:
    """Put a model that is on this computer to use: the program, the model and the recipe the engine reads."""
    need_weights(Path(models_dir))
    meta, audio_cpp_dir = STEM_MODELS[model_id], Path(models_dir) / "audio.cpp"
    server = server_in_place()
    if server is None:
        _unpack_audiocpp_server(files["audiocpp-server"])
    elif server == audiocpp_server_path():
        _write_build_json()
    kit_store.place(files[model_id], audio_cpp_dir / meta["filename"])
    _write_json_atomic(
        audio_cpp_dir / f"{model_id}.json",
        {
            "family": meta["family"],
            "kind": "sep",
            "backend": _audiocpp_backend(),
            "path": meta["filename"],
            "license": meta["license"],
        },
    )


def install_stem_model(
    models_dir: Path,
    model_id: str = "htdemucs-6s",
    *,
    progress_cb: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    """Install audiocpp_server and a HTDemucs model with its recipe."""
    if model_id not in STEM_MODELS:
        raise ValueError(
            f"Unknown stem model {model_id!r}. Supported models: {', '.join(STEM_MODELS)}."
        )
    kit_store.require("audiocpp-server")
    root = Path(models_dir)
    need_weights(root)
    kit_store.take_over(root)
    kit_store.install(model_id, have={"audiocpp-server"} if server_in_place() else (), say=progress_cb, cancelled=cancelled)
    finish_stem_model(root, model_id, kit_store.usable())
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
            "ffmpeg is required to mix stem audio files, but was not found. The desktop app contains it, "
            "so reinstall the app if you see this there."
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
