"""Lightweight pure-ffmpeg MP4 video exporter for SG-03 Tape Deck."""

from __future__ import annotations

import math
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any

from .client import windows_no_window_kwargs

SUPPORTED_STYLES: tuple[str, ...] = ("waveform", "spectrum", "black")
SUPPORTED_RESOLUTIONS: tuple[str, ...] = ("1280x720", "1920x1080")

# SG-03 Tape Deck dark studio palette
BG_STUDIO_HEX = "#101318"
BG_BLACK_HEX = "#0d1015"
ACCENT_COLORS = "0x4ADE80|0x38BDF8"


def _parse_resolution(resolution: str) -> tuple[int, int]:
    """Validate and parse a supported 'WxH' resolution string."""
    if resolution not in SUPPORTED_RESOLUTIONS:
        raise ValueError(
            f"Unsupported resolution {resolution!r}. "
            f"Supported resolutions: {', '.join(SUPPORTED_RESOLUTIONS)}."
        )
    w_str, h_str = resolution.split("x", 1)
    return int(w_str), int(h_str)


def _probe_audio_duration(audio_path: Path) -> float:
    """Probe audio duration in seconds via ffprobe, with stdlib wave fallback for WAV."""
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        try:
            proc = subprocess.run(
                [
                    ffprobe,
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    str(audio_path),
                ],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=20,
                **windows_no_window_kwargs(force=True),
            )
            if proc.returncode == 0 and proc.stdout.strip():
                val = float(proc.stdout.strip().splitlines()[0])
                if math.isfinite(val) and val > 0:
                    return val
        except Exception:
            pass

    if audio_path.suffix.lower() == ".wav":
        try:
            with wave.open(str(audio_path), "rb") as wf:
                rate = wf.getframerate()
                if rate > 0:
                    return wf.getnframes() / float(rate)
        except Exception:
            pass

    return 0.0


def _even_dim(value: float, minimum: int = 64) -> int:
    """Round a dimension to an even integer at least `minimum`."""
    return max(minimum, (int(value) // 2) * 2)


def _has_x264(ffmpeg: str) -> bool:
    """Whether this ffmpeg encodes with x264. The one in the desktop app does not: x264 is GPL."""
    proc = subprocess.run(
        [ffmpeg, "-hide_banner", "-encoders"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=60,
        **windows_no_window_kwargs(force=True),
    )
    return b" libx264 " in (proc.stdout or b"")


def _build_ffmpeg_command(
    ffmpeg: str,
    audio_path: Path,
    tmp_out: Path,
    *,
    style: str,
    width: int,
    height: int,
    title: str = "",
    subtitle: str = "",
    x264: bool = True,
) -> list[str]:
    """Construct the ffmpeg command line for the requested visual style."""
    cmd: list[str] = [ffmpeg, "-y", "-v", "error", "-i", str(audio_path)]

    if style == "black":
        cmd.extend(
            [
                "-f",
                "lavfi",
                "-i",
                f"color=c={BG_BLACK_HEX}:s={width}x{height}:r=24",
                "-map",
                "1:v:0",
                "-map",
                "0:a:0",
            ]
        )
    elif style == "waveform":
        wave_h = _even_dim(height * 0.48)
        filter_graph = (
            f"color=c={BG_STUDIO_HEX}:s={width}x{height}:r=30[bg];"
            f"[0:a]showwaves=s={width}x{wave_h}:mode=cline:rate=30:"
            f"colors={ACCENT_COLORS}:scale=sqrt[wave];"
            f"[bg][wave]overlay=0:(H-h)/2:shortest=1[v]"
        )
        cmd.extend(
            [
                "-filter_complex",
                filter_graph,
                "-map",
                "[v]",
                "-map",
                "0:a:0",
            ]
        )
    elif style == "spectrum":
        spec_h = _even_dim(height * 0.50)
        filter_graph = (
            f"color=c={BG_STUDIO_HEX}:s={width}x{height}:r=30[bg];"
            f"[0:a]showfreqs=s={width}x{spec_h}:rate=30:mode=bar:fscale=log:"
            f"ascale=sqrt:colors={ACCENT_COLORS}:win_size=2048[spec];"
            f"[bg][spec]overlay=0:(H-h)/2:shortest=1[v]"
        )
        cmd.extend(
            [
                "-filter_complex",
                filter_graph,
                "-map",
                "[v]",
                "-map",
                "0:a:0",
            ]
        )
    else:
        raise ValueError(
            f"Unsupported video export style {style!r}. "
            f"Supported styles: {', '.join(SUPPORTED_STYLES)}."
        )

    if x264:
        cmd.extend(["-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "fast", "-crf", "21"])
        if style == "black":
            cmd.extend(["-tune", "stillimage"])
    else:
        # OpenH264 has no constant quality, and without a bit rate it takes 200 kbit/s.
        rate = "300k" if style == "black" else ("8M" if height > 720 else "4M")
        cmd.extend(["-c:v", "libopenh264", "-pix_fmt", "yuv420p", "-b:v", rate])

    cmd.extend(
        [
            "-c:a",
            "aac",
            "-b:a",
            "320k",
            "-ar",
            "48000",
            "-movflags",
            "+faststart",
            "-shortest",
        ]
    )

    if title.strip():
        cmd.extend(["-metadata", f"title={title.strip()}"])
    if subtitle.strip():
        cmd.extend(["-metadata", f"comment={subtitle.strip()}"])

    cmd.append(str(tmp_out))
    return cmd


def _is_missing_showfreqs_error(stderr: str) -> bool:
    """Return True if ffmpeg stderr indicates the build lacks the showfreqs filter."""
    lower = stderr.lower()
    return "showfreqs" in lower and (
        "no such filter" in lower
        or "not found" in lower
        or "invalid argument" in lower
        or "error initializing" in lower
    )


def export_track_mp4(
    audio_path: Path,
    output_path: Path,
    *,
    style: str = "waveform",
    resolution: str = "1280x720",
    title: str = "",
    subtitle: str = "",
) -> dict[str, Any]:
    """Export an audio track to an H.264/AAC MP4 video using pure ffmpeg.

    Visual styles:
    - ``"waveform"``: SG-03 dark studio canvas with stereo waveform overlay.
    - ``"spectrum"``: SG-03 dark studio canvas with log-frequency spectrum bars
      (automatically falls back to ``showwaves`` if the ffmpeg build lacks ``showfreqs``).
    - ``"black"``: Minimal dark-studio canvas encoded with ``-tune stillimage``.
    """
    src = Path(audio_path).expanduser().resolve()
    out = Path(output_path)

    if not src.is_file():
        raise FileNotFoundError(f"Audio file not found: {src}")

    if out.exists() and out.is_dir():
        raise ValueError(f"Output path must be a file path, not a directory: {out}")

    if style not in SUPPORTED_STYLES:
        raise ValueError(
            f"Unsupported video export style {style!r}. "
            f"Supported styles: {', '.join(SUPPORTED_STYLES)}."
        )

    width, height = _parse_resolution(resolution)

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError(
            "ffmpeg is required to export MP4 video, but was not found. The desktop app contains it, "
            "so reinstall the app if you see this there. "
            "Install ffmpeg (e.g. `brew install ffmpeg`, `apt install ffmpeg`, or "
            "`winget install Gyan.FFmpeg`) and try again."
        )

    dur = _probe_audio_duration(src)
    x264 = _has_x264(ffmpeg)
    out.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.NamedTemporaryFile(
        dir=out.parent,
        prefix=f".{out.stem}.",
        suffix=".tmp.mp4",
        delete=False,
    ) as tf:
        tmp_out = Path(tf.name)

    try:
        effective_style = style
        cmd = _build_ffmpeg_command(
            ffmpeg,
            src,
            tmp_out,
            style=effective_style,
            width=width,
            height=height,
            title=title,
            subtitle=subtitle,
            x264=x264,
        )
        proc = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=600,
            **windows_no_window_kwargs(force=True),
        )

        if proc.returncode != 0 and style == "spectrum":
            err_text = (proc.stderr or b"").decode("utf-8", errors="replace").strip()
            if _is_missing_showfreqs_error(err_text):
                effective_style = "waveform"
                cmd = _build_ffmpeg_command(
                    ffmpeg,
                    src,
                    tmp_out,
                    style=effective_style,
                    width=width,
                    height=height,
                    title=title,
                    subtitle=subtitle,
                    x264=x264,
                )
                proc = subprocess.run(
                    cmd,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    timeout=600,
                    **windows_no_window_kwargs(force=True),
                )

        if proc.returncode != 0 or not tmp_out.is_file():
            err = (proc.stderr or b"").decode("utf-8", errors="replace").strip()
            raise RuntimeError(
                f"ffmpeg failed to export MP4 ({effective_style}, {resolution}): "
                f"{err or f'exit code {proc.returncode}'}"
            )

        if dur <= 0.0:
            dur = _probe_audio_duration(tmp_out)

        tmp_out.replace(out)
    finally:
        if tmp_out.exists():
            tmp_out.unlink(missing_ok=True)

    return {
        "video_path": str(out),
        "style": style,
        "resolution": resolution,
        "duration_seconds": round(dur, 2),
        "size_bytes": out.stat().st_size,
    }
