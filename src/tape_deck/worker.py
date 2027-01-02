"""Persistent JSON-RPC worker for Tape Deck Electron desktop app."""

from __future__ import annotations

import argparse
import atexit
import contextlib
import inspect
import json
import math
import os
import re
import secrets
import shutil
import signal
import struct
import sys
import tempfile
import threading
import time
import urllib.parse
import uuid
import wave
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from .abc_skeleton import generate_abc_skeleton
from .audio_tagger import (
    OnnxTaggerRequiredError,
    ensure_local_audio_tagger,
    get_tagger_status,
    install_local_audio_tagger,
)
from .bundled_tools import use_bundled_tools
from .catalog import TemplateLibrary
from .client import (
    SUPPORTED_AUDIO_FORMATS,
    AceMusicError,
    AceMusicManager,
    EngineBusy,
    EngineRuns,
    ProjectPaths,
    _parse_semver,
    windows_no_window_kwargs,
)
from .constants import (
    APP_VERSION,
    DEFAULT_LOOP_MODE_PENALTY,
    DEFAULT_MUSIC_ABC,
    DEFAULT_MUSIC_HISSYFILTER,
    DEFAULT_MUSIC_LOOP_PENALTY,
    DEFAULT_SFX_LOOP_PENALTY,
    QUALITY_PRESETS,
    is_8bit_chiptune_context,
    resolve_music_loop_penalty,
    resolve_sampler_and_steps,
)
from . import data_folder, gpu_env, kit_service, kit_store
from .gpu import read_gpu_memory
from .home_move import HomeMoveError, _write_json_atomic, finish_move
from .kit_service import KitService
from .musician import (
    PRESET_AUDIO_MANIFEST,
    PRESET_ID_ALIASES,
    compile_modular_composition,
    compile_musician_recipe,
    get_musician_catalog,
)
from .nes_synth import NES_DRUM_MODES, SUPPORTED_NES_FORMATS, render_abc_to_nes_2a03
from .qa import evaluate_track_record_qa
from .score_transfer import (
    build_instrumental_render_prompt,
    build_vocal_draft_prompt,
    has_vocal_melody,
    infer_draft_language,
    transfer_vocal_to_ins,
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


def _keyscale_from_abc_key(abc_key: str | None) -> str:
    raw = str(abc_key or "").strip()
    if not raw:
        return "C major"
    m = re.match(
        r"^([A-Ga-g])([#b♯♭]?)\s*(m|min|minor|dor|dorian|phr|phryg|phrygian|loc|locr|locrian|"
        r"maj|major|ion|ionian|lyd|lydian|mix|mixolydian)?$",
        raw,
        re.IGNORECASE,
    )
    if not m:
        return raw
    root = m.group(1).upper() + (m.group(2) or "").replace("♯", "#").replace("♭", "b")
    mode = (m.group(3) or "").lower()
    if mode in ("m", "min", "minor", "dor", "dorian", "phr", "phryg", "phrygian", "loc", "locr", "locrian"):
        return f"{root} minor"
    return f"{root} major"


def _abc_key_from_keyscale(keyscale: str | None) -> str:
    m = re.fullmatch(
        r"([A-Ga-g])\s*([#♯b♭]?)\s*(m|min|minor|maj|major)?",
        str(keyscale or "").strip(),
        re.IGNORECASE,
    )
    if not m:
        return "C"
    minor = bool(m.group(3) and m.group(3).lower() in ("m", "min", "minor"))
    acc = (m.group(2) or "").replace("♯", "#").replace("♭", "b")
    return f"{m.group(1).upper()}{acc}{'m' if minor else ''}"


def _build_fixture_vocal_draft_abc(
    bpm: int = 108,
    keyscale: str = "C major",
    timesignature: int = 4,
) -> str:
    """Synthesize a clean 6-section multi-voice ABC score for fixture-mode Vocal->Ins transfer."""
    abc_key = _abc_key_from_keyscale(keyscale)
    meter = f"{int(timesignature) if timesignature in (3, 4, 6) else 4}/4"
    if meter == "3/4":
        return (
            f"X:1\nT:\nM:3/4\nL:1/16\nQ:1/4={int(bpm or 108)}\n"
            'V: Vocal clef=treble name="Vocal Melody" snm="Vocal"\n'
            'V: Ins clef=treble name="Ins Melody" snm="Inst."\n'
            f"K:{abc_key}\n"
            "% intro\nV: Vocal\n\"C\"z12|\"G\"z12|\nV: Ins\nc4e4g4|b4g4d4|\n"
            "% verse\nV: Vocal\n\"Am\"A4c4e4|\"F\"c4A4F4|\nw: soft light in room\nV: Ins\nA,6E6|F,6C6|\n"
            "% chorus\nV: Vocal\n\"C\"g4e4c4|\"G\"d4B4G4|\nw: hold the theme high\nV: Ins\nC,6G,6|G,6D6|\n"
            "% bridge\nV: Vocal\n\"Dm\"f4e4d4|\"E7\"B4^G4E4|\nw: drift through the night\nV: Ins\nD,6A,6|E,6B,6|\n"
            "% chorus\nV: Vocal\n\"C\"g4a4g4|\"G\"d4e4d4|\nw: let ech-oes ring\nV: Ins\nC,6G,6|G,6D6|\n"
            "% outro\nV: Vocal\n\"F\"c4A4\"G\"B4|\"C\"c12|\nw: fade in-to dawn\nV: Ins\nF,6G,6|C,12|\n"
        )
    return (
        f"X:1\nT:\nM:4/4\nL:1/16\nQ:1/4={int(bpm or 108)}\n"
        'V: Vocal clef=treble name="Vocal Melody" snm="Vocal"\n'
        'V: Ins clef=treble name="Ins Melody" snm="Inst."\n'
        f"K:{abc_key}\n"
        "% intro\nV: Vocal\n\"C\"z16|\"G\"z16|\nV: Ins\nc4e4g4c'4|b4g4d4B4|\n"
        "% verse\nV: Vocal\n\"Am\"A4c4e4d4|\"F\"c4A4F8|\nw: soft light a-cross the room\nV: Ins\nA,8E8|F,8C8|\n"
        "% chorus\nV: Vocal\n\"C\"g4e4c4e4|\"G\"d4B4G8|\nw: hold the mel-o-dy high\nV: Ins\nC,8G,8|G,8D8|\n"
        "% bridge\nV: Vocal\n\"Dm\"f4e4d4c4|\"E7\"B4^G4E8|\nw: drift-ing through the night\nV: Ins\nD,8A,8|E,8B,8|\n"
        "% chorus\nV: Vocal\n\"C\"g4a4g4e4|\"G\"d4e4d8|\nw: let the ech-oes ring\nV: Ins\nC,8G,8|G,8D8|\n"
        "% outro\nV: Vocal\n\"F\"c4A4\"G\"B4d4|\"C\"c16|\nw: fade in-to the dawn\nV: Ins\nF,8G,8|C,16|\n"
    )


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


_SAFE_TRACK_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")
_SAFE_STEM_NAME_RE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,31}")
_SAFE_PRESET_AUDIO_KEY_RE = re.compile(
    r"[A-Za-z0-9][A-Za-z0-9_-]{0,80}(?:@[A-Za-z0-9][A-Za-z0-9_-]{0,60})?"
)
_ACEMUSIC_LATENT_FRAME_RATE = 25.0


def _safe_stems_dir(outputs_dir: Path, track_id: str) -> Path:
    if not _SAFE_TRACK_ID_RE.fullmatch(track_id):
        raise ValueError(f"Invalid track_id: {track_id!r}")
    stems_root = (outputs_dir / "stems").resolve()
    stems_dir = (stems_root / track_id).resolve()
    if not stems_dir.is_relative_to(stems_root) or stems_dir == stems_root:
        raise ValueError(f"Unsafe stems path for track_id: {track_id!r}")
    return stems_dir


def _safe_stem_file(base_dir: Path, stem_name: str, ext: str = "wav") -> Path:
    if not _SAFE_STEM_NAME_RE.fullmatch(stem_name):
        raise ValueError(f"Invalid stem name: {stem_name!r}")
    root_resolved = base_dir.resolve()
    dest = (root_resolved / f"{stem_name}.{ext}").resolve()
    if not dest.is_relative_to(root_resolved):
        raise ValueError(f"Unsafe stem destination path for {stem_name!r}")
    return dest


def _put_stems(staging: Path, stems_dir: Path) -> None:
    """Give a finished set of stems its place. The set before it stays beside it, with whatever the user put there."""
    if not os.path.lexists(stems_dir):
        staging.replace(stems_dir)
        return
    spare = data_folder.aside_name(stems_dir)
    try:
        stems_dir.rename(spare)
        try:
            staging.replace(stems_dir)
        except OSError:
            spare.rename(stems_dir)
            raise
    except OSError as exc:  # On Windows, a file in it that is open.
        staging.replace(spare)
        raise AceMusicError(f"The new stems are in {spare}, because the earlier ones in {stems_dir} are in use: {exc}") from exc


def _delete_stems(stems_dir: Path) -> None:
    """Delete the stems of a track, earlier sets too. What the user put beside them stays."""
    earlier = [path for path in stems_dir.parent.glob(f"{stems_dir.name}.old*") if re.fullmatch(r"\.old(-\d+)?", path.name.removeprefix(stems_dir.name))]
    for folder in (stems_dir, *earlier):
        names = {f"{name}.wav" for name in ("drums", "bass", "other", "vocals", "guitar", "piano")}
        try:
            names |= {Path(str(stem["audio_path"])).name for stem in json.loads((folder / "stems.json").read_text(encoding="utf-8"))["stems"]}
        except (OSError, ValueError, KeyError, TypeError):
            pass
        for name in (*names, "stems.json"):
            try:
                (folder / name).unlink(missing_ok=True)
            except OSError as exc:
                print(f"[delete] {folder / name}: {exc}", file=sys.stderr, flush=True)
        try:
            folder.rmdir()
        except OSError:
            pass  # Not empty, or not there.


def _check_stems_last_attempt(st: dict[str, Any]) -> None:
    last_attempt = st.get("last_attempt")
    if isinstance(last_attempt, dict):
        la_status = str(last_attempt.get("status") or "").lower()
        la_error = str(last_attempt.get("error") or "").strip()
        if la_status in ("failed", "error", "cancelled", "canceled", "stopped") or la_error:
            detail = la_error or la_status or "unknown error"
            raise AceMusicError(f"Stem separation failed ({la_status or 'error'}): {detail}")
    elif isinstance(last_attempt, str):
        la_low = last_attempt.strip().lower()
        if la_low in ("failed", "error", "cancelled", "canceled", "stopped"):
            raise AceMusicError(f"Stem separation failed ({la_low}).")


def _parse_optional_hissyfilter(raw: Any, *, preserve_zero: bool = False) -> float | None:
    if raw in (None, ""):
        return None
    try:
        val = float(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid hissyfilter value: {raw!r}") from exc
    if not math.isfinite(val) or val < 0.0 or val > 1.0:
        raise ValueError(f"hissyfilter must be a finite number in 0.0..1.0, got {raw!r}")
    if val == 0.0:
        return 0.0 if preserve_zero else None
    rounded = round(val, 4)
    return rounded if rounded > 0.0 else val


def _default_stem_catalog(installed_models: list[str]) -> list[dict[str, Any]]:
    installed_set = set(installed_models)
    return [
        {
            "id": "htdemucs",
            "name": "HTDemucs (4 Stems)",
            "stems": ["drums", "bass", "other", "vocals"],
            "installed": "htdemucs" in installed_set,
        },
        {
            "id": "htdemucs-6s",
            "name": "HTDemucs 6s (6 Stems)",
            "stems": ["drums", "bass", "other", "vocals", "guitar", "piano"],
            "installed": "htdemucs-6s" in installed_set,
        },
    ]


def _analyze_wav_metrics(wav_path: Path) -> tuple[float, float, float]:
    """Return (duration_seconds, peak_0_to_1, rms_0_to_1) for 16-bit or 24-bit PCM WAV files."""
    try:
        with wave.open(str(wav_path), "rb") as rf:
            sr = rf.getframerate()
            nframes = rf.getnframes()
            sw = rf.getsampwidth()
            nch = rf.getnchannels()
            dur = (nframes / sr) if sr > 0 else 0.0
            if sw not in (2, 3) or nframes <= 0 or nch <= 0:
                return round(dur, 2), 0.5, 0.25
            raw = rf.readframes(min(nframes, sr * 10))
            if sw == 2:
                count = len(raw) // 2
                if count <= 0:
                    return round(dur, 2), 0.0, 0.0
                step = max(1, (count // nch) // 8000)
                samples = struct.unpack(f"<{count}h", raw[: count * 2])
                peak = 0.0
                sq_sum = 0.0
                n = 0
                stride = step * nch
                for idx in range(0, count, stride):
                    for ch_off in range(nch):
                        pos = idx + ch_off
                        if pos >= count:
                            break
                        s = abs(samples[pos]) / 32768.0
                        if s > peak:
                            peak = s
                        sq_sum += s * s
                        n += 1
                rms = math.sqrt(sq_sum / max(1, n))
                return round(dur, 2), round(peak, 4), round(rms, 4)

            # 24-bit signed little-endian PCM
            frame_bytes = 3 * nch
            avail_frames = len(raw) // frame_bytes
            if avail_frames <= 0:
                return round(dur, 2), 0.0, 0.0
            step = max(1, avail_frames // 8000)
            peak = 0.0
            sq_sum = 0.0
            n = 0
            for f_idx in range(0, avail_frames, step):
                base = f_idx * frame_bytes
                for ch_off in range(nch):
                    off = base + ch_off * 3
                    val = int.from_bytes(raw[off : off + 3], "little", signed=True)
                    s = abs(val) / 8388608.0
                    if s > peak:
                        peak = s
                    sq_sum += s * s
                    n += 1
            rms = math.sqrt(sq_sum / max(1, n))
            return round(dur, 2), round(peak, 4), round(rms, 4)
    except Exception:
        return 0.0, 0.5, 0.25


def _generate_fixture_stem_wav(
    dest: Path,
    stem_name: str,
    duration: float = 2.0,
    bpm: int = 108,
) -> tuple[float, float, float]:
    """Synthesize a distinct short real WAV stem file for offline E2E audition & mixing."""
    sr = 22050
    dur = max(1.0, min(float(duration), 4.0))
    total_frames = int(sr * dur)
    stem_freqs = {
        "drums": (90.0, 180.0, 0.32),
        "bass": (110.0, 164.81, 0.30),
        "other": (329.63, 493.88, 0.22),
        "vocals": (440.0, 554.37, 0.26),
        "guitar": (293.66, 369.99, 0.24),
        "piano": (261.63, 392.00, 0.25),
    }
    f1, f2, amp = stem_freqs.get(stem_name, (261.63, 329.63, 0.24))
    dest.parent.mkdir(parents=True, exist_ok=True)
    frames = bytearray()
    beat_hz = max(0.5, bpm / 60.0)
    for i in range(total_frames):
        t = i / sr
        env = min(1.0, i / (sr * 0.02)) * min(1.0, (total_frames - i) / (sr * 0.04))
        if stem_name == "drums":
            beat_pos = (t * beat_hz) % 1.0
            gate = math.exp(-beat_pos * 10.0)
            s = amp * gate * (math.sin(2 * math.pi * f1 * t) + 0.4 * math.sin(2 * math.pi * f2 * t))
        else:
            mod = 0.72 + 0.28 * math.sin(2 * math.pi * (beat_hz * 0.5) * t)
            s = amp * mod * (0.65 * math.sin(2 * math.pi * f1 * t) + 0.35 * math.sin(2 * math.pi * f2 * t))
        val = max(-32767, min(32767, int(s * env * 28000)))
        frames.extend(struct.pack("<hh", val, val))
    with wave.open(str(dest), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(frames))
    return _analyze_wav_metrics(dest)


def _mix_wav_stems_python(stem_files: list[tuple[Path, float]], output_path: Path) -> float:
    """Pure-Python 16-bit / 24-bit PCM WAV stem mixer fallback (zero external binary dependency)."""
    tracks_pcm: list[tuple[list[float], float]] = []
    sr = 22050
    nchannels = 2
    max_samples = 0
    for path, raw_vol in stem_files:
        vol = float(raw_vol)
        if not math.isfinite(vol) or vol < 0.0 or vol > 2.0:
            raise ValueError(f"Invalid stem volume {raw_vol!r}; expected finite value in 0.0..2.0.")
        if vol <= 0.001:
            continue
        if not path.is_file():
            raise FileNotFoundError(f"Stem audio file not found: {path}")
        with wave.open(str(path), "rb") as rf:
            sw = rf.getsampwidth()
            if sw not in (2, 3):
                raise ValueError(
                    f"Unsupported WAV sample width ({sw * 8}-bit) in {path}; "
                    "only 16-bit and 24-bit PCM WAV are supported."
                )
            sr = rf.getframerate()
            nchannels = rf.getnchannels()
            nframes = rf.getnframes()
            raw = rf.readframes(nframes)
            if sw == 2:
                count = len(raw) // 2
                ints = struct.unpack(f"<{count}h", raw[: count * 2])
                samples = [v / 32768.0 for v in ints]
            else:
                count = len(raw) // 3
                samples = [
                    int.from_bytes(raw[i * 3 : i * 3 + 3], "little", signed=True) / 8388608.0
                    for i in range(count)
                ]
            tracks_pcm.append((samples, vol))
            if count > max_samples:
                max_samples = count
    if not tracks_pcm or max_samples <= 0:
        raise ValueError("At least one unmuted stem (volume > 0.001) is required to mix.")

    mixed = [0.0] * max_samples
    for samples, vol in tracks_pcm:
        for i, val in enumerate(samples):
            mixed[i] += val * vol

    peak = max((abs(v) for v in mixed), default=0.0)
    scale = (0.95 / peak) if peak > 0.95 else 1.0
    out_ints = [max(-32767, min(32767, int(round(v * scale * 32767.0)))) for v in mixed]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_path), "wb") as wf:
        wf.setnchannels(nchannels)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{len(out_ints)}h", *out_ints))
    return round((max_samples / max(1, nchannels)) / max(1, sr), 2)


def _generate_fixture_section_wav(
    parent_path: Path,
    dest: Path,
    start_seconds: float,
    end_seconds: float,
    length_seconds: float | None,
    bpm: int = 108,
    variant: int = 0,
    seed: int = 0,
) -> float:
    """Synthesize a fixture WAV representing replace, insert, or cut section edits."""
    is_cut = length_seconds is not None and length_seconds == 0.0
    if is_cut:
        sr = 44100
        nch = 2
        if parent_path.is_file():
            try:
                with wave.open(str(parent_path), "rb") as rf:
                    if rf.getsampwidth() == 2 and rf.getnchannels() in (1, 2):
                        sr = rf.getframerate()
                        nch = rf.getnchannels()
                        total = rf.getnframes()
                        f_start = min(total, max(0, int(sr * start_seconds)))
                        f_end = min(total, max(f_start, int(sr * end_seconds)))
                        prefix = rf.readframes(f_start)
                        rf.setpos(f_end)
                        suffix = rf.readframes(max(0, total - f_end))
                        combined = prefix + suffix
                        if combined:
                            dest.parent.mkdir(parents=True, exist_ok=True)
                            with wave.open(str(dest), "wb") as wf:
                                wf.setnchannels(nch)
                                wf.setsampwidth(2)
                                wf.setframerate(sr)
                                wf.writeframes(combined)
                            return round((len(combined) // (2 * nch)) / sr, 2)
            except Exception:
                pass
        return _generate_fixture_wav(dest, duration=2.0, bpm=bpm, variant=variant)

    cut_at = max(0.5, min(start_seconds, 2.5))
    return _generate_fixture_retake_wav(
        parent_path,
        dest,
        at_seconds=cut_at,
        bpm=bpm,
        variant=variant + 1,
        seed=seed,
    )


def _read_stems_dir(stems_dir: Path) -> tuple[str | None, list[dict[str, Any]]]:
    """Read cached stem metadata or discover stem audio files in outputs/stems/<track_id>/."""
    if not stems_dir.is_dir():
        return None, []
    meta_file = stems_dir / "stems.json"
    if meta_file.is_file():
        try:
            data = json.loads(meta_file.read_text(encoding="utf-8"))
            stems_raw = data.get("stems") if isinstance(data, dict) else None
            if isinstance(stems_raw, list):
                valid = [
                    s for s in stems_raw
                    if isinstance(s, dict) and Path(str(s.get("audio_path") or "")).is_file()
                ]
                if valid:
                    return (str(data.get("model")) if data.get("model") else None), valid
        except Exception:
            pass
    found: list[dict[str, Any]] = []
    for p in sorted(stems_dir.iterdir()):
        if p.is_file() and p.suffix.lower() in {".wav", ".flac", ".mp3", ".ogg"}:
            _, peak, rms = _analyze_wav_metrics(p) if p.suffix.lower() == ".wav" else (0.0, 0.5, 0.25)
            found.append(
                {
                    "name": p.stem,
                    "audio_path": str(p),
                    "peak": peak,
                    "rms": rms,
                }
            )
    return None, found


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
        self.set_aside: list[str] = []  # Damaged files of the user under their new names, until the user has seen them.
        self.settings = self._load_settings()
        self.tracks: list[dict[str, Any]] = self._load_tracks()
        self.custom_presets: list[dict[str, Any]] = self._load_custom_presets()
        with contextlib.suppress(OSError):  # Those of this start are named in any case.
            seen = self.settings.get("set_aside_seen")
            self.set_aside = [str(path) for path in data_folder.damaged_files(self.home_dir) if not isinstance(seen, list) or self._mark(path) not in seen]

        self._lock = threading.RLock()
        self._engine_op_lock = threading.Lock()
        self._active_stems_tracks: set[str] = set()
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
        self._reverse_caps_cache: tuple[float, dict[str, Any]] | None = None
        self._fixture_engine_version: str = "fixture"
        self._fixture_hissyfilter_ready: bool = True
        self._fixture_audio_encoder_ready: bool = True
        self._fixture_stem_models: list[str] = ["htdemucs-6s"]

        self.base_home = self.home_dir  # Where the note about a moved data folder is; main() may name another one.
        self.in_use: data_folder.InUse | None = None  # What main() holds of it.
        self._moving = False
        self._updating = False  # The app is about to be replaced by another version.
        self._calls = 0  # Requests under way, because not every one that writes has a job.
        self._move_ended = threading.Event()
        self._move_ended.set()
        self.manager = self._build_manager()
        self.kit_service = KitService(lambda: self.manager, self._use_weights, self._busy)
        online_enabled = self.settings.get("online_library_enabled", True) and not fixture_mode
        custom_origin = os.environ.get("TAPE_DECK_LIBRARY_ORIGIN") or self.settings.get("library_origin")
        self.library = TemplateLibrary(
            home_dir=self.home_dir,
            bundled_dir=self.bundled_showcase_dir,
            origin=custom_origin or None,
            enabled=bool(online_enabled or bool(os.environ.get("TAPE_DECK_LIBRARY_ORIGIN"))),
        )
        # Background non-blocking refresh of online library
        if self.library.enabled:
            self.library.refresh_async(force=False)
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
            if bin_path:
                gpu_env.adopt(self.manager)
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
                    self._fail_job(job["id"], exc)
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
        gpu_env.stop()
        self._move_ended.wait()  # It is cancelled now and takes back what it copied.
        if not self.fixture_mode:
            self.manager.cleanup_owned_service()
        kit_store.close()

    def _stored(self, file: Path, kind: type) -> Any:
        """What a file of the user holds, None when there is none. Only a missing one counts as empty: what cannot be
        read stops the start, and what is damaged is renamed and named in the app, or the next save would replace it."""
        try:
            content = file.read_bytes()
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise data_folder.DataFolderError("unreadable", f"Could not read {file}: {exc}", file=file) from exc
        try:
            data = json.loads(content.decode("utf-8-sig"))  # Some editors put a mark at the start.
        except (ValueError, RecursionError):
            data = None
        if isinstance(data, kind):
            return data
        self._keep_damaged(file)
        return None

    def _keep_damaged(self, file: Path) -> None:
        try:
            self.set_aside.append(str(data_folder.set_aside(file)))
        except OSError as exc:
            raise data_folder.DataFolderError("unreadable", f"{file} is damaged and could not be renamed: {exc}", file=file) from exc

    def _stored_rows(self, file: Path, valid: Callable[[dict[str, Any]], bool]) -> list[dict[str, Any]]:
        data = self._stored(file, list) or []
        rows = [row for row in data if isinstance(row, dict) and valid(row)]
        if len(rows) != len(data):
            # A copy, so that there is a list at any moment: without one the next start would show an empty library.
            kept = data_folder.aside_name(file)
            try:
                try:
                    shutil.copy2(file, kept)
                    data_folder._flush([kept])
                    _write_json_atomic(file, rows)
                except BaseException:
                    kept.unlink(missing_ok=True)
                    raise
            except OSError as exc:
                raise data_folder.DataFolderError("unreadable", f"{file} has damaged entries, and it could not be written without them: {exc}", file=file) from exc
            self.set_aside.append(str(kept))
        return rows

    @staticmethod
    def _mark(kept: Path) -> str:
        """Tells a damaged file from a later one under the same name."""
        return f"{kept.name}@{kept.stat().st_mtime_ns}"

    def _load_settings(self) -> dict[str, Any]:
        defaults: dict[str, Any] = {
            "models_dir": "",
            "model_source": "auto",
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
        if (loaded := self._stored(self.settings_file, dict)) is not None:
            saved = loaded
            defaults.update(saved)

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
            _write_json_atomic(self.settings_file, self.settings)
            if os.name != "nt":
                try:
                    os.chmod(self.settings_file, 0o600)
                except OSError:
                    pass

    def _load_tracks(self) -> list[dict[str, Any]]:
        # A song whose file is not there stays: its disk may be away, and only the user deletes songs.
        tracks = self._stored_rows(self.tracks_index_file, lambda t: bool(t.get("id") and isinstance(t.get("audio_path"), str)))
        self._missing_files = {t["audio_path"] for t in tracks if not os.path.isfile(t["audio_path"])}
        self._missing_looked_at, self._missing_looking = time.monotonic(), False
        return tracks

    def _missing_files_now(self) -> set[str]:
        """Songs whose file is not there. Those that were missing at the start are looked for again in the background, at most
        every 30 s: a share that is away can take seconds for each of them, and `state` must not wait."""
        with self._lock:
            if self._missing_files and not self._missing_looking and time.monotonic() - self._missing_looked_at >= 30.0 and not self._shutting_down.is_set():
                self._missing_looking = True
                threading.Thread(target=self._look_for_missing, daemon=True).start()
            return self._missing_files

    def _look_for_missing(self) -> None:
        missing = {path for path in self._missing_files if not os.path.isfile(path)}
        with self._lock:
            self._missing_files, self._missing_looked_at, self._missing_looking = missing, time.monotonic(), False

    def _save_tracks(self) -> None:
        _write_json_atomic(self.tracks_index_file, self.tracks)

    def _compute_track_qa(
        self,
        track: dict[str, Any],
        recipe_payload: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Compute quantitative per-track QA safely without ever failing a completed render."""
        try:
            qa_kwargs: dict[str, Any] = {}
            if not self.fixture_mode:
                try:
                    sig_params = inspect.signature(evaluate_track_record_qa).parameters
                    if "models_dir" in sig_params or any(
                        p.kind == inspect.Parameter.VAR_KEYWORD for p in sig_params.values()
                    ):
                        qa_kwargs["models_dir"] = self.manager.paths.models_dir
                except (TypeError, ValueError):
                    pass
            qa = evaluate_track_record_qa(track, recipe_payload, **qa_kwargs)
            if isinstance(qa, dict):
                return qa
        except Exception:
            pass
        if not self.fixture_mode:
            return None
        creation_mode = str(track.get("creation_mode") or "").strip().lower()
        genre_key = str(track.get("genre_key") or "").strip().lower()
        if creation_mode == "sfx" or genre_key.startswith("sfx"):
            return {
                "total_score": 96.4,
                "grade": "S",
                "passed": True,
                "kind": "sfx",
                "breakdown": {
                    "duration_fit": 25.0,
                    "signal_quality": 24.4,
                    "spectral_fit": 24.0,
                    "envelope_fit": 23.0,
                },
                "metrics": {
                    "rms_dbfs": -14.2,
                    "peak_dbfs": -1.0,
                    "duration_seconds": float(track.get("duration_seconds") or track.get("duration") or 3.0),
                    "spectral_centroid_hz": 1180.0,
                },
                "issues": [],
            }
        return {
            "total_score": 96.4,
            "grade": "S",
            "passed": True,
            "kind": "music",
            "breakdown": {
                "plan_adherence": 29.0,
                "audio_fidelity": 24.4,
                "semantic_alignment": 24.0,
                "acoustic_profile": 19.0,
            },
            "metrics": {
                "rms_dbfs": -14.8,
                "crest_db": 11.2,
                "clipped_ratio": 0.0,
                "stereo_width": 0.32,
                "onset_density_hz": 2.4,
                "spectral_centroid_hz": 1420.0,
                "scale_chroma_energy": 0.84,
            },
            "issues": [],
        }

    def _load_custom_presets(self) -> list[dict[str, Any]]:
        return self._stored_rows(self.custom_presets_file, lambda p: bool(p.get("id") and isinstance(p.get("composition"), dict)))

    def _save_custom_presets(self) -> None:
        _write_json_atomic(self.custom_presets_file, self.custom_presets)

    def _build_manager(self) -> AceMusicManager:
        with self._lock:
            custom_models = self.settings.get("models_dir") or ""
            port = int(self.settings.get("port") or 23765)
        models_path = Path(custom_models).expanduser().resolve() if custom_models else None
        paths = ProjectPaths.discover(root=self.home_dir, models_dir=models_path)
        return AceMusicManager(paths=paths, port=port)

    def _use_weights(self, folder: Path) -> None:
        with self._lock:
            self.settings["models_dir"] = "" if folder == self.home_dir / "models" else str(folder)
            self._save_settings()
            self._rebuild_manager()

    def _busy(self) -> bool:
        with self._lock:
            return any(j["status"] in ("running", "queued") for j in self.jobs)

    def _move_data(self, target: Path) -> dict[str, Any]:
        """Move the data folder. Afterwards this worker answers nothing more: the app starts another one there."""
        if not target.is_absolute():
            raise data_folder.DataFolderError("choose", "Choose a folder")
        # The library refreshes itself in the background and writes there; holding this keeps it from starting.
        refreshing = self.library._refresh_lock
        if not refreshing.acquire(timeout=15):
            raise data_folder.DataFolderError("jobs", "Wait until the running jobs are finished.")
        try:
            with self._lock:
                if self._moving or self._busy() or self._calls or self.kit_service.active:
                    raise data_folder.DataFolderError("jobs", "Wait until the running jobs are finished.")
                job, cancel = self._create_job("data", "Move the data folder", {"label_key": "job.data"})
                self._moving = True
                self._move_ended.clear()
        except BaseException:
            refreshing.release()
            raise
        ended, last = False, ()  # `ended`: this worker must not write into the folder again.

        def progress(stage: str, done: int, total: int) -> None:
            nonlocal last
            if (now := (stage, done * 100 // max(1, total))) != last:
                last = now
                self._show_step(job["id"], {"stage": stage, "bytes_done": done, "bytes_total": total})

        try:
            if not self.fixture_mode and self.manager.service_status().get("running"):
                self.manager.stop_service()
            now = data_folder.move(self.base_home, target, use=self.in_use, progress=progress, cancelled=cancel.is_set)
            ended = True
            try:
                return data_folder.describe(self.base_home)
            except (OSError, data_folder.DataFolderError):  # The disk is gone since; the next worker says so.
                return {"path": str(now), "home": str(self.base_home), "free": 0, "left": "", "needed": False}
        except InterruptedError:
            self._update_job(job["id"], status="cancelled", finished_at=time.time())
            raise
        except BaseException as exc:
            ended = ended or not data_folder.is_in(self.base_home, self.home_dir)
            if isinstance(exc, data_folder.DataFolderError):
                exc.ended = ended
            self._fail_job(job["id"], exc)
            raise
        finally:
            if not ended:
                self._moving = False
                refreshing.release()
            self._move_ended.set()

    def prepare_update(self) -> dict[str, bool]:
        """Whether something runs that an update must not end. When nothing does, nothing new starts until resume."""
        with self._lock:
            busy = bool(self._moving or self._busy() or self._calls or self.kit_service.active)
            # The installer of Windows ends every program of the app, so also a command in a terminal.
            busy = busy or self.in_use is not None and self.in_use.others()
            self._updating = not busy
            return {"busy": busy}

    def resume_after_update(self) -> dict[str, bool]:
        with self._lock:
            self._updating = False
        return {"ok": True}

    def _create_engine_job(self, kind: str, label: str, extra: dict[str, Any] | None = None) -> tuple[dict[str, Any], threading.Event]:
        """For what installs the engine or its environment: one at a time, and not while the engine starts."""
        with self._lock:
            kinds = ("deploy", "runtime", "service", "upgrade", "addon")
            if any(job["kind"] in kinds and job["status"] in ("running", "queued") for job in self.jobs):
                raise EngineBusy()
            return self._create_job(kind, label, extra)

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
            self._refuse_new_work()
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

    def _refuse_new_work(self) -> None:
        if self._moving:  # Anything written to the old folder now would be lost.
            raise data_folder.DataFolderError("moving", "The data folder is being moved. Try again when that is finished.")
        if self._updating:
            raise data_folder.DataFolderError("updating", "Tape Deck is being updated. Try again after the restart.")

    def _show_step(self, jid: str, step: dict[str, Any]) -> None:
        """Progress as kakunouko reports it, for the app to say in its language."""
        values = {"name": step.get("component") or step.get("file") or "", "amount": kit_store.amount(step)}
        self._update_job(jid, message=kit_store.describe(step), message_key=f"job.step.{step['stage']}", message_values=values)

    def _fail_job(self, jid: str, exc: BaseException) -> None:
        self._update_job(
            jid, status="failed", error=str(exc), error_key=getattr(exc, "key", None), error_values=getattr(exc, "values", {}), finished_at=time.time(),
        )

    def _update_job(self, jid: str, **fields: Any) -> None:
        if "message" in fields:
            fields.setdefault("message_key", None)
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
            models_dir = kit_service.sidecar_models_dir(self.manager)
        caps = {
            "cli": detect_local_ai_clis(),
            "tagger": get_tagger_status(models_dir),
        }
        with self._lock:
            self._reverse_caps_cache = (time.monotonic(), caps)
        return caps

    def _is_hissyfilter_ready(self) -> bool:
        if self.fixture_mode:
            with self._lock:
                return bool(self._fixture_hissyfilter_ready)
        try:
            addons = self.manager.detect_addons_status()
            return bool(addons.get("hissyfilter_ready"))
        except Exception:
            return False

    def _engine_capabilities(self) -> dict[str, Any]:
        if self.fixture_mode:
            with self._lock:
                ver = self._fixture_engine_version
                hf_ready = self._fixture_hissyfilter_ready
                ae_ready = self._fixture_audio_encoder_ready
                installed_models = list(self._fixture_stem_models)
            catalog = _default_stem_catalog(installed_models)
            try:
                from .stems import get_stems_install_status

                st = get_stems_install_status(kit_service.sidecar_models_dir(self.manager))
                if isinstance(st, dict) and isinstance(st.get("catalog"), list) and st["catalog"]:
                    installed_set = set(installed_models)
                    catalog = [
                        {**dict(item), "installed": item.get("id") in installed_set}
                        for item in st["catalog"]
                        if isinstance(item, dict)
                    ]
            except Exception:
                pass
            return {
                "version": ver,
                "supports_section_edit": True,
                "supports_rerender": True,
                "supports_encode": True,
                "hissyfilter_ready": hf_ready,
                "audio_encoder_ready": ae_ready,
                "stems_engine_ready": True,
                "installed_stem_models": installed_models,
                "stem_catalog": catalog,
            }

        addons = self.manager.detect_addons_status()
        binary_ver = addons.get("binary_version")
        parsed = _parse_semver(binary_ver)
        v041_plus = bool(parsed is not None and parsed >= (0, 4, 1))
        installed_models = list(addons.get("installed_stem_models") or [])
        stem_catalog = list(addons.get("stem_catalog") or []) or _default_stem_catalog(installed_models)
        return {
            "version": binary_ver,
            "supports_section_edit": v041_plus,
            "supports_rerender": v041_plus,
            "supports_encode": v041_plus,
            "hissyfilter_ready": bool(addons.get("hissyfilter_ready")),
            "audio_encoder_ready": bool(addons.get("audio_encoder_ready")),
            "stems_engine_ready": bool(addons.get("stems_engine_ready")),
            "installed_stem_models": installed_models,
            "stem_catalog": stem_catalog,
        }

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
        engine_caps = self._engine_capabilities()

        with self._lock:
            missing = self._missing_files_now()
            busy = any(j["status"] in ("running", "queued") for j in self.jobs)
            jobs_copy = [dict(j) for j in self.jobs]
            # state is polled every 0.8-3.5 s: recipes stay out of it and are read with track.recipe.
            tracks_copy = [
                {**{k: v for k, v in t.items() if k != "recipe"}, "has_recipe": bool(t.get("recipe")), **({"missing": True} if t.get("audio_path") in missing else {})}
                for t in self.tracks
            ]
            settings_copy = dict(self.settings)
            api_key_set = bool(str(settings_copy.get("style_reverse_api_key") or "").strip())
            settings_copy["style_reverse_api_key"] = ""
            settings_copy["style_reverse_api_key_set"] = api_key_set

        sample_dirs = [self.home_dir / "outputs" / "musician_samples"]
        if self.bundled_showcase_dir:
            sample_dirs.append(self.bundled_showcase_dir / "audio")
            sample_dirs.append(self.bundled_showcase_dir.parent / "musician_samples")

        musician_cat = get_musician_catalog(
            samples_dirs=sample_dirs,
            cache_audio_dir=self.library.cache_audio_dir,
        )
        with self._lock:
            musician_cat["custom_presets"] = [dict(p) for p in self.custom_presets]

        return {
            "app_version": APP_VERSION,
            "home_dir": str(self.home_dir),
            "busy": busy,
            "setup": doc,
            "engine_capabilities": engine_caps,
            "settings": settings_copy,
            "jobs": jobs_copy,
            "tracks": tracks_copy,
            "library": self.library.snapshot(),
            "musician": musician_cat,
            "gpu_memory": self._gpu_memory_now(),
            "set_aside": list(self.set_aside),
        }

    def handle(
        self,
        method: str,
        params: dict[str, Any],
        *,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
    ) -> Any:
        if method in ("state", "job.cancel", "data.move"):
            return self._handle(method, params, on_progress=on_progress)
        with self._lock:
            self._refuse_new_work()
            self._calls += 1
        try:
            return self._handle(method, params, on_progress=on_progress)
        finally:
            with self._lock:
                self._calls -= 1

    def begin_kit_call(self, ident: Any) -> bool:
        with self._lock:
            free = not (self._moving or self._updating)
            if free:
                self.kit_service.begin(ident)
            return free

    def _handle(
        self,
        method: str,
        params: dict[str, Any],
        *,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
    ) -> Any:
        if method == "state":
            return self.state()

        if method == "setup.check":
            return self.state()

        if method == "setup.set":
            with self._lock:
                before = str(self.settings.get("models_dir") or "")
                if (chosen := str(params.get("models_dir") or "")) and chosen != before:
                    data_folder.refuse_program_folder(chosen)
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
                    if (chosen := str(params["models_dir"] or "")) and chosen != before:
                        Path(chosen).expanduser().mkdir(parents=True, exist_ok=True)  # Only now: later it may be on a missing disk.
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
            # Auto-detect existing local installation (e.g. kakunouko shared store, developer checkout, or ~/.tape-deck)
            candidates = [
                self.home_dir / "models",
                Path.home() / ".tape-deck" / "models",
                Path.home() / ".local" / "share" / "acemusic" / "models",
            ]
            if not self.fixture_mode:
                try:
                    if (kit_music := kit_store.music_model_dir()) is not None:
                        candidates.insert(1, kit_music)
                except Exception:
                    pass
            for cand in candidates:
                st = self.manager.detect_models_status(cand)
                if st["ready"]:
                    self._use_weights(cand)
                    break
            return self.state()

        if method == "setup.importOfflineBundle":
            manifest_path = Path(str(params.get("manifest_path") or "")).expanduser().resolve()
            job, cancel = self._create_engine_job("deploy", "Import offline bundle", {"label_key": "job.importBundle"})
            try:
                self.kit_service.load_bundle(
                    manifest_path,
                    origin=self.library.origin,
                    step=lambda step: self._show_step(job["id"], step),
                    cancelled=cancel.is_set,
                )
            except InterruptedError:
                self._update_job(job["id"], status="cancelled", message="Cancelled", finished_at=time.time())
                return self.state()
            except Exception as exc:
                self._fail_job(job["id"], exc)
                raise
            self._update_job(job["id"], status="complete", message="Offline bundle imported", message_key="job.imported", finished_at=time.time())
            return self.state()

        if method == "data.get":
            return data_folder.describe(self.base_home)

        if method == "data.move":
            return self._move_data(Path(str(params.get("path") or "")))

        if method == "setup.deploy":
            with self._lock:
                source = str(params.get("source") or self.settings.get("model_source") or "auto")
                pypi_mirror = str(params.get("pypi_mirror") or self.settings.get("pypi_mirror") or "tsinghua")
                precision = params.get("precision") or self.settings.get("precision") or None
            job, cancel = self._create_engine_job("deploy", f"Deploy ACE-Music-V1-Flash ({source})")

            def _run_deploy() -> None:
                try:
                    kit_service.deploy_with_kakunouko(
                        self.manager,
                        source=source,
                        pypi_mirror=pypi_mirror,
                        precision=precision,
                        use_weights=self._use_weights,
                        progress=lambda step: self._show_step(job["id"], step),
                        status_cb=lambda m: self._update_job(job["id"], message=m),
                        cancelled=cancel.is_set,
                    )
                    with self._lock:
                        self._reverse_caps_cache = None
                    self._update_job(
                        job["id"],
                        status="complete",
                        message="Deployment complete",
                        finished_at=time.time(),
                    )
                except InterruptedError:
                    self._update_job(job["id"], status="cancelled", message="Cancelled", finished_at=time.time())
                except Exception as exc:
                    self._fail_job(job["id"], exc)

            threading.Thread(target=_run_deploy, daemon=True).start()
            return self.state()

        if method == "setup.runtime":
            # The engine would be using what is replaced; while it runs, its environment works anyway.
            if not self.fixture_mode and self.manager.service_status().get("running"):
                raise EngineRuns()
            if self.manager._starting:  # By a song, which is no job of the engine.
                raise EngineBusy()
            with self._lock:
                pypi_mirror = str(self.settings.get("pypi_mirror") or "tsinghua")
            job, cancel = self._create_engine_job("runtime", "GPU environment")

            def _run_runtime() -> None:
                try:
                    if not self.fixture_mode:
                        kit_service.fetch(
                            self.manager, "install", "engine",
                            progress=lambda step: self._show_step(job["id"], step), cancelled=cancel.is_set,
                        )
                        self.manager.setup_runtime(
                            pypi_mirror=pypi_mirror, repair=True, cancelled=cancel.is_set,
                            progress_cb=lambda m: self._update_job(job["id"], message=m, message_key=None, message_values=None),
                        )
                    self._update_job(job["id"], status="complete", message="The GPU environment is ready", finished_at=time.time())
                except InterruptedError:
                    self._update_job(job["id"], status="cancelled", message="Cancelled", finished_at=time.time())
                except Exception as exc:
                    self._fail_job(job["id"], exc)

            threading.Thread(target=_run_runtime, daemon=True).start()
            return self.state()

        if method == "setup.serviceStart":
            if self.fixture_mode:
                return self.state()
            with self._lock:
                precision = params.get("precision") or self.settings.get("precision") or None
                staged = bool(params.get("staged", self.settings.get("staged", False)))
            if gpu_env.working.locked():
                raise EngineBusy()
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
                    self._fail_job(job["id"], exc)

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

        if method == "musician.downloadSample":
            raw_id = str(params.get("id") or "").strip()
            variant_id = str(params.get("variant_id") or params.get("variant") or "").strip()
            if not raw_id or not _SAFE_PRESET_AUDIO_KEY_RE.fullmatch(raw_id):
                raise AceMusicError(f"Invalid preset audition sample id: {raw_id!r}")
            if variant_id and not _SAFE_PRESET_AUDIO_KEY_RE.fullmatch(variant_id):
                raise AceMusicError(f"Invalid preset variant id: {variant_id!r}")
            if variant_id and variant_id != "default" and "@" not in raw_id:
                preset_id = f"{raw_id}@{variant_id}"
            elif raw_id.endswith("@default"):
                preset_id = raw_id[: -len("@default")]
            else:
                preset_id = raw_id
            audio_rec = PRESET_AUDIO_MANIFEST.get(preset_id)
            legacy_stem: str | None = None
            if not audio_rec and preset_id in PRESET_ID_ALIASES:
                parent_id, vid = PRESET_ID_ALIASES[preset_id]
                legacy_stem = preset_id
                preset_id = f"{parent_id}@{vid}"
                audio_rec = PRESET_AUDIO_MANIFEST.get(preset_id)
            if not audio_rec:
                raise AceMusicError(f"Unknown preset audition sample: {preset_id}")
            if "@" in preset_id and legacy_stem is None:
                p_part, v_part = preset_id.split("@", 1)
                for old_id, (alias_p, alias_v) in PRESET_ID_ALIASES.items():
                    if alias_p == p_part and alias_v == v_part:
                        legacy_stem = old_id
                        break
            # 1. Check SHA-256 local cache first (matching get_musician_catalog order)
            local_path: Path | None = self.library.resolve_audio_record(audio_rec)
            # 2. Fall back to local sample directories (user outputs/musician_samples or dev showcase audio)
            if local_path is None:
                sample_dirs = [self.home_dir / "outputs" / "musician_samples"]
                if self.bundled_showcase_dir:
                    sample_dirs.append(self.bundled_showcase_dir / "audio")
                    sample_dirs.append(self.bundled_showcase_dir.parent / "musician_samples")
                raw_stems = [preset_id]
                if legacy_stem:
                    raw_stems.append(legacy_stem)
                rec_fname = str(audio_rec.get("filename") or "").strip()
                if rec_fname and "/" not in rec_fname and "\\" not in rec_fname and ".." not in rec_fname:
                    raw_stems.append(Path(rec_fname).stem)
                stems: list[str] = []
                for s in raw_stems:
                    if not s or "/" in s or "\\" in s or ".." in s:
                        continue
                    if s not in stems:
                        stems.append(s)
                    if "-" in s:
                        alt = s.replace("-", "_", 1)
                        if alt not in stems:
                            stems.append(alt)
                for d in sample_dirs:
                    if not d.is_dir():
                        continue
                    d_root = d.resolve()
                    for stem in stems:
                        for ext in ("mp3", "wav", "flac"):
                            cand = (d_root / f"{stem}.{ext}").resolve()
                            if cand.is_relative_to(d_root) and cand.is_file() and cand.stat().st_size > 1024:
                                local_path = cand
                                break
                        if local_path:
                            break
                    if local_path:
                        break
            # 3. Online on-demand download + SHA-256 cache
            if local_path is None:
                local_path = self.library.ensure_audio_record(audio_rec)
            return {"id": preset_id, "audio_path": str(local_path), "state": self.state()}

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

        if method == "score.toInstrumental":
            abc_text = params.get("abc")
            if not isinstance(abc_text, str) or not abc_text.strip():
                raise AceMusicError("score.toInstrumental requires a non-empty abc string")
            overlap = str(params.get("overlap") or "vocal").strip() or "vocal"
            try:
                return transfer_vocal_to_ins(abc_text, overlap=overlap)
            except ValueError as exc:
                raise AceMusicError(str(exc)) from exc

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
            is_sfx = creation_mode == "sfx"
            raw_abc = params.get("abc")
            plan_caption_prompt = True if is_sfx else bool(params.get("plan_caption_prompt", False))
            plan_caption = str(params.get("plan_caption") or "").strip() or (prompt if (is_sfx or plan_caption_prompt) else None)
            raw_quality = str(params.get("quality") or "").strip().lower() or None
            if raw_quality is not None and raw_quality not in QUALITY_PRESETS:
                raise AceMusicError(
                    f"Unsupported quality tier: {raw_quality!r} (expected one of: fast, default, high)"
                )
            raw_sampler = str(params.get("sampler") or "").strip() or None
            raw_steps = int(params["steps"]) if params.get("steps") not in (None, "") else None
            sampler, steps = resolve_sampler_and_steps(
                raw_sampler, raw_steps, is_sfx=is_sfx, quality=raw_quality
            )
            sampling = params.get("sampling") if isinstance(params.get("sampling"), dict) else None
            cfg_scale = float(params["cfg_scale"]) if params.get("cfg_scale") not in (None, "") else None
            score = None if is_sfx else (str(params.get("score") or "").strip() or None)
            abc = False if is_sfx else (True if score else (DEFAULT_MUSIC_ABC if raw_abc is None else bool(raw_abc)))
            score_semitones = (
                None
                if is_sfx
                else (int(params["score_semitones"]) if params.get("score_semitones") not in (None, "") else None)
            )
            score_octaves = (
                None
                if is_sfx
                else (int(params["score_octaves"]) if params.get("score_octaves") not in (None, "") else None)
            )
            raw_hissy = _parse_optional_hissyfilter(params.get("hissyfilter"), preserve_zero=True)
            user_direction = str(params.get("user_direction") or "").strip()
            recipe = _clean_track_recipe(params.get("recipe"))
            if raw_hissy is None:
                hissy_ctx: dict[str, Any] = {
                    "creation_mode": creation_mode,
                    "category": str(params.get("genre_key") or ""),
                    "preset_id": str(params.get("template_id") or ""),
                    "prompt": prompt,
                }
                if isinstance(recipe, dict):
                    hissy_ctx.update(recipe)
                is_chiptune_auto = is_8bit_chiptune_context(hissy_ctx)
                hissyfilter: float | None = (
                    DEFAULT_MUSIC_HISSYFILTER
                    if (not is_sfx and not is_chiptune_auto and self._is_hissyfilter_ready())
                    else None
                )
            elif raw_hissy == 0.0:
                hissyfilter = None
            else:
                hissyfilter = raw_hissy

            instrumental_strategy = str(params.get("instrumental_strategy") or "organic-arc").strip().lower()
            if instrumental_strategy not in ("organic-arc", "vocal-score-transfer"):
                instrumental_strategy = "organic-arc"
            draft_lyrics = str(params.get("draft_lyrics") or "")
            keep_vocal_reference = bool(params.get("keep_vocal_reference", False))
            loop_mode = bool(params.get("loop_mode", False))
            if not is_sfx:
                sampling = json.loads(json.dumps(sampling)) if sampling else {}
                if not isinstance(sampling.get("music"), dict):
                    sampling["music"] = {}
                music_sampling = sampling["music"]
                music_sampling["penalty"] = resolve_music_loop_penalty(
                    music_sampling.get("penalty"), loop_mode=loop_mode
                )

            use_score_transfer = (
                creation_mode == "instrumental"
                and instrumental_strategy == "vocal-score-transfer"
                and bool(draft_lyrics.strip())
                and not bool(score)
            )
            form_method: str | None = (
                "vocal-score-transfer"
                if use_score_transfer
                else ("organic-arc" if creation_mode == "instrumental" else None)
            )

            # Suno-style default 2 takes (1, 2, or 4)
            take_count = int(params.get("take_count") if params.get("take_count") not in (None, "") else 2)
            take_count = max(1, min(4, take_count))
            take_strategy = str(params.get("take_strategy") or "twin-seeds")
            if take_strategy not in ("twin-seeds", "safe-vs-creative"):
                take_strategy = "twin-seeds"

            fmt = str(params.get("format") or "mp3").lower()
            if self.fixture_mode:
                fmt = "wav"
            elif fmt not in SUPPORTED_AUDIO_FORMATS:
                fmt = "mp3"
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

            writes_score = bool(abc or score or use_score_transfer)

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
                    take_sampling = take_sampling or {}
                    if not isinstance(take_sampling.get("music"), dict):
                        take_sampling["music"] = {}
                    if not isinstance(take_sampling.get("plan"), dict):
                        take_sampling["plan"] = {}
                    if idx % 2 == 0:
                        variant_tag = "safe"
                        # Preserve user/preset lock_plan_caption so unlocked presets keep ACE's
                        # rich CoT arrangement expansion; keep temperature in the sweet spot (0.95).
                        take_sampling["music"]["temperature"] = 0.95
                        take_sampling["plan"]["temperature"] = 0.95
                    else:
                        variant_tag = "creative"
                        take_plan_cap = None
                        take_plan_lock = False
                        take_sampling["music"]["temperature"] = 1.10
                        take_sampling["plan"]["temperature"] = 1.08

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
                """None when cancelled. A finished vocal reference is in `cfg["vocal"]`, also when this fails after it."""
                t0 = time.monotonic()
                track_id = uuid.uuid4().hex[:12]
                suffix = f"_take{chr(65 + cfg['idx'])}" if take_count > 1 else ""
                filename = f"{ts}_{_slugify(title)}{suffix}_{track_id[:6]}.{fmt}"
                out_path = self.manager.paths.tracks_dir / filename
                take_title = f"{title}" if take_count == 1 else f"{title} · {cfg['label']}"

                eff_prompt = prompt
                eff_lyrics = lyrics
                eff_language = language
                eff_abc = abc
                eff_score = score
                eff_plan_cap = cfg["plan_caption"]
                eff_plan_lock = cfg["plan_caption_prompt"]
                transfer_stats: dict[str, Any] | None = None
                source_vocal_track_id: str | None = None

                if use_score_transfer:
                    draft_lang = infer_draft_language(draft_lyrics, language)
                    vocal_caption = build_vocal_draft_prompt(prompt, draft_lang)
                    prefix = f"[{cfg['label']} {cfg['idx'] + 1}/{take_count}] " if take_count > 1 else ""
                    draft_abc: str | None = None

                    if keep_vocal_reference:
                        vocal_track_id = uuid.uuid4().hex[:12]
                        vocal_filename = f"{ts}_{_slugify(title)}{suffix}_vocalref_{vocal_track_id[:6]}.{fmt}"
                        vocal_out_path = self.manager.paths.tracks_dir / vocal_filename
                        vocal_title = f"{take_title} (Vocal Ref)"
                        v_t0 = time.monotonic()

                        if self.fixture_mode:
                            fixture_target = duration or 90
                            self._update_job(
                                job["id"],
                                message=f"{prefix}Rendering vocal reference for score transfer ...",
                                progress=_take_progress(cfg["idx"], "score", 0.0, float(fixture_target)),
                            )
                            time.sleep(0.05)
                            if cancel.is_set():
                                return None
                            v_dur = _generate_fixture_wav(
                                vocal_out_path,
                                duration=min(float(fixture_target), 4.0),
                                bpm=bpm or 108,
                                variant=cfg["idx"],
                            )
                            draft_abc = _build_fixture_vocal_draft_abc(
                                bpm=bpm or 108,
                                keyscale=keyscale or "C major",
                                timesignature=timesignature,
                            )
                            v_elapsed = time.monotonic() - v_t0
                            vocal_rec: dict[str, Any] = {
                                "id": vocal_track_id,
                                "session_id": f"fixture-vocalref-{uuid.uuid4().hex[:8]}",
                                "batch_id": batch_id,
                                "take_index": cfg["idx"],
                                "take_count": take_count,
                                "take_label": f"{cfg['label']} · Vocal Ref",
                                "take_variant": "vocal-ref",
                                "take_strategy": take_strategy,
                                "creation_mode": "vocal",
                                "sfx_dsp": None,
                                "user_direction": user_direction,
                                "title": vocal_title,
                                "base_title": f"{title} (Vocal Ref)",
                                "prompt": vocal_caption,
                                "lyrics": draft_lyrics,
                                "language": draft_lang,
                                "instrumental": False,
                                "genre_key": genre_key,
                                "template_id": template_id,
                                "audio_path": str(vocal_out_path),
                                "filename": vocal_out_path.name,
                                "format": "wav",
                                "duration": fixture_target,
                                "duration_seconds": round(v_dur, 2),
                                "elapsed_seconds": round(v_elapsed, 2),
                                "bpm": bpm or 108,
                                "keyscale": keyscale or "C major",
                                "timesignature": timesignature,
                                "seed": cfg["seed"],
                                "plan": {
                                    "bpm": bpm or 108,
                                    "keyscale": keyscale or "C major",
                                    "timesignature": timesignature,
                                    "duration": fixture_target,
                                    "language": draft_lang,
                                    "caption": vocal_caption,
                                },
                                "score_abc": draft_abc,
                                "score_path": None,
                                "loop_mode": bool(loop_mode),
                                "favorite": False,
                                "created_at": datetime.now().isoformat(timespec="seconds"),
                            }
                        else:
                            def _on_vocal_event(ev: dict[str, Any]) -> None:
                                stg = ev.get("stage")
                                if stg in ("planning", "score", "render"):
                                    self._update_job(
                                        job["id"],
                                        progress=_take_progress(cfg["idx"], stg, bars=ev.get("bars")),
                                        message=f"{prefix}Rendering vocal reference ({stg}) ...",
                                    )
                                elif stg == "audio":
                                    self._update_job(
                                        job["id"],
                                        progress=_take_progress(
                                            cfg["idx"], "render", ev["rendered_seconds"], ev["target_seconds"]
                                        ),
                                        message=f"{prefix}Vocal reference {ev['rendered_seconds']:.1f}s / {ev['target_seconds']:.0f}s ...",
                                    )

                            v_res = self.manager.generate(
                                caption=vocal_caption,
                                output_path=vocal_out_path,
                                lyrics=draft_lyrics,
                                duration=duration,
                                bpm=bpm,
                                keyscale=keyscale,
                                timesignature=timesignature,
                                seed=cfg["seed"],
                                language=draft_lang,
                                abc=True,
                                plan_caption=None,
                                plan_caption_prompt=False,
                                sampler=sampler,
                                steps=steps,
                                sampling=cfg["sampling"],
                                cfg_scale=cfg_scale,
                                hissyfilter=hissyfilter,
                                audio_format=fmt,
                                auto_start=True,
                                save_metadata=True,
                                progress_cb=lambda m: self._update_job(job["id"], message=f"{prefix}[Vocal Ref] {m}"),
                                event_cb=_on_vocal_event,
                                cancel_event=cancel,
                            )
                            draft_abc = v_res.score_abc
                            vocal_rec = {
                                "id": vocal_track_id,
                                "session_id": v_res.session_id,
                                "batch_id": batch_id,
                                "take_index": cfg["idx"],
                                "take_count": take_count,
                                "take_label": f"{cfg['label']} · Vocal Ref",
                                "take_variant": "vocal-ref",
                                "take_strategy": take_strategy,
                                "creation_mode": "vocal",
                                "sfx_dsp": None,
                                "user_direction": user_direction,
                                "title": vocal_title,
                                "base_title": f"{title} (Vocal Ref)",
                                "prompt": vocal_caption,
                                "lyrics": draft_lyrics,
                                "language": draft_lang,
                                "instrumental": False,
                                "genre_key": genre_key,
                                "template_id": template_id,
                                "audio_path": str(v_res.output_path),
                                "filename": v_res.output_path.name,
                                "format": v_res.audio_format,
                                "duration": duration or (round(v_res.duration_seconds, 2) if v_res.duration_seconds else v_res.plan.get("duration")),
                                "duration_seconds": v_res.duration_seconds,
                                "elapsed_seconds": round(v_res.elapsed_seconds, 2),
                                "bpm": v_res.plan.get("bpm") or bpm,
                                "keyscale": v_res.plan.get("keyscale") or keyscale,
                                "timesignature": v_res.plan.get("timesignature") or timesignature,
                                "seed": v_res.seed,
                                "plan": v_res.plan,
                                "score_abc": draft_abc,
                                "score_path": str(v_res.score_path) if v_res.score_path else None,
                                "loop_mode": bool(loop_mode),
                                "favorite": False,
                                "created_at": datetime.now().isoformat(timespec="seconds"),
                            }
                        cfg["vocal"] = vocal_rec
                        if not (draft_abc and draft_abc.strip()):
                            raise AceMusicError(
                                "Vocal reference render did not produce an ABC score for vocal-score-transfer."
                            )
                        source_vocal_track_id = vocal_track_id
                    else:
                        # Fast score-only path (~4s on GPU; skips Music Tokens, DiT & Audio Decoder)
                        if self.fixture_mode:
                            fixture_target = duration or 90
                            self._update_job(
                                job["id"],
                                message=f"{prefix}Composing draft vocal score (score-only) ...",
                                progress=_take_progress(cfg["idx"], "score", 0.0, float(fixture_target)),
                            )
                            time.sleep(0.05)
                            if cancel.is_set():
                                return None
                            draft_abc = _build_fixture_vocal_draft_abc(
                                bpm=bpm or 108,
                                keyscale=keyscale or "C major",
                                timesignature=timesignature,
                            )
                        else:
                            def _on_score_only_progress(ev: dict[str, Any]) -> None:
                                stg = ev.get("stage")
                                if stg == "queued":
                                    self._update_job(
                                        job["id"],
                                        progress=_take_progress(cfg["idx"], "queued"),
                                        message=f"{prefix}Waiting for GPU queue (score-only) ...",
                                    )
                                elif stg == "plan" and isinstance(ev.get("plan"), dict):
                                    self._update_job(
                                        job["id"],
                                        plan=ev["plan"],
                                        progress=_take_progress(cfg["idx"], "score"),
                                        message=f"{prefix}Draft plan ready, writing ABC score ...",
                                    )
                                elif stg in ("planning", "score"):
                                    self._update_job(
                                        job["id"],
                                        progress=_take_progress(cfg["idx"], "score", bars=ev.get("bars")),
                                        message=f"{prefix}Composing draft score ({ev.get('bars') or 0} bars) ...",
                                    )

                            score_res = self.manager.compose_score_only(
                                caption=vocal_caption,
                                lyrics=draft_lyrics,
                                duration=duration,
                                bpm=bpm,
                                keyscale=keyscale,
                                timesignature=timesignature,
                                language=draft_lang,
                                seed=cfg["seed"],
                                sampling=cfg["sampling"],
                                auto_start=True,
                                progress_cb=_on_score_only_progress,
                                cancel_event=cancel,
                            )
                            draft_abc = score_res["score_abc"]

                    if cancel.is_set():
                        return None

                    # Step 2: Deterministic Vocal -> Ins ABC score transfer
                    assert draft_abc is not None
                    transfer_res = transfer_vocal_to_ins(draft_abc, overlap="vocal")
                    transferred_abc = transfer_res["abc"]
                    transfer_stats = {
                        "moved": int(transfer_res["moved"]),
                        "trimmed": int(transfer_res["trimmed"]),
                        "dropped": int(transfer_res["dropped"]),
                        "chords_kept": int(transfer_res["chords_kept"]),
                        "sections": list(transfer_res["sections"]),
                        "post_has_vocal": bool(has_vocal_melody(transferred_abc)),
                    }

                    # Step 3: Pure instrumental render locked to transferred ABC score
                    eff_prompt = build_instrumental_render_prompt(prompt)
                    if eff_plan_cap:
                        eff_plan_cap = build_instrumental_render_prompt(eff_plan_cap)
                    eff_score = transferred_abc
                    eff_lyrics = ""
                    eff_language = None
                    eff_abc = True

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
                            "caption": f"Fixture musical arrangement ({cfg['variant']}) for: {eff_prompt}",
                        },
                    )
                    for stage in ("planning", *(("score",) if writes_score else ()), "render"):
                        self._update_job(job["id"], progress=_take_progress(cfg["idx"], stage, 0.0, float(fixture_target)))
                        time.sleep(float(os.environ.get("TAPE_DECK_TEST_STEP", 0.1)))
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
                    fixture_track: dict[str, Any] = {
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
                        "prompt": eff_prompt,
                        "lyrics": eff_lyrics,
                        "instrumental": True if use_score_transfer else (
                            not bool(eff_lyrics.strip()) or all(
                                ln.strip().startswith("[") and ln.strip().endswith("]")
                                for ln in eff_lyrics.splitlines()
                                if ln.strip()
                            )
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
                            "caption": f"Fixture musical arrangement ({cfg['variant']}) for: {eff_prompt}",
                        },
                        "score_abc": eff_score or (FIXTURE_SCORE if eff_abc else None),
                        "score_path": None,
                        "loop_mode": bool(loop_mode),
                        "favorite": False,
                        "created_at": datetime.now().isoformat(timespec="seconds"),
                    }
                    if form_method is not None:
                        fixture_track["form_method"] = form_method
                    if transfer_stats is not None:
                        fixture_track["transfer_stats"] = transfer_stats
                    if source_vocal_track_id is not None:
                        fixture_track["source_vocal_track_id"] = source_vocal_track_id
                    return fixture_track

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
                    staged_flag = bool(self.settings.get("staged", False)) or self.manager.is_staged_active()
                res = self.manager.generate(
                    caption=eff_prompt,
                    output_path=out_path,
                    lyrics=eff_lyrics,
                    duration=duration,
                    bpm=bpm,
                    keyscale=keyscale,
                    timesignature=timesignature,
                    seed=cfg["seed"],
                    language=eff_language,
                    abc=eff_abc,
                    plan_caption=eff_plan_cap,
                    plan_caption_prompt=eff_plan_lock,
                    sampler=sampler,
                    steps=steps,
                    sampling=cfg["sampling"],
                    cfg_scale=cfg_scale,
                    score=eff_score,
                    score_semitones=score_semitones,
                    score_octaves=score_octaves,
                    concurrency=(min(2, take_count) if (take_count > 1 and not staged_flag) else 1),
                    hissyfilter=hissyfilter,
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
                live_track: dict[str, Any] = {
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
                    "prompt": eff_prompt,
                    "lyrics": eff_lyrics,
                    "instrumental": True if (creation_mode == "sfx" or use_score_transfer) else (not bool(eff_lyrics.strip()) or all(
                        ln.strip().startswith("[") and ln.strip().endswith("]")
                        for ln in eff_lyrics.splitlines()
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
                    "score_abc": res.score_abc or eff_score,
                    "score_path": str(res.score_path) if res.score_path else None,
                    "loop_mode": bool(loop_mode),
                    "favorite": False,
                    "created_at": datetime.now().isoformat(timespec="seconds"),
                }
                if form_method is not None:
                    live_track["form_method"] = form_method
                if transfer_stats is not None:
                    live_track["transfer_stats"] = transfer_stats
                if source_vocal_track_id is not None:
                    live_track["source_vocal_track_id"] = source_vocal_track_id
                return live_track

            def _run_generate() -> None:
                # Deterministic batch ordering: primary instrumental takes first ([Take A, Take B, ...]),
                # followed by any paired vocal references ([Vocal Ref A, Vocal Ref B, ...]).
                # Both `self.tracks` (newest batch prefix) and job `results` preserve this exact order,
                # and a finished vocal reference is kept when its instrumental take fails or is cancelled.
                ins_results: list[dict[str, Any]] = []
                vocal_results: list[dict[str, Any]] = []

                def _commit(rec: dict[str, Any] | None, vocal_rec: dict[str, Any] | None) -> None:
                    if rec is not None:
                        rec["qa"] = self._compute_track_qa(rec, recipe)
                    if vocal_rec is not None:
                        vocal_rec["qa"] = self._compute_track_qa(vocal_rec, recipe)
                    with self._lock:
                        # Keep instrumental takes at [0..len(ins_results)-1] and vocal refs right after them
                        if rec is not None:
                            ins_results.append(rec)
                            ins_pos = min(len(ins_results) - 1, len(self.tracks))
                            self.tracks.insert(ins_pos, {**rec, "recipe": recipe} if recipe else rec)
                        if vocal_rec is not None:
                            vocal_results.append(vocal_rec)
                            voc_pos = min(len(ins_results) + len(vocal_results) - 1, len(self.tracks))
                            self.tracks.insert(voc_pos, {**vocal_rec, "recipe": recipe} if recipe else vocal_rec)
                        if rec is not None or vocal_rec is not None:
                            self._save_tracks()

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
                        try:
                            rec = _render_single_take(c)
                        except BaseException:
                            _commit(None, c.get("vocal"))
                            raise
                        _commit(rec, c.get("vocal"))
                        if rec is None:
                            break

                    results = ins_results + vocal_results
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
                            message=f"Saved {len(ins_results)} take(s): {results[0]['filename']}" if results else "Completed",
                            result=results[0] if results else None,
                            results=results,
                            finished_at=time.time(),
                        )
                except Exception as exc:
                    results = ins_results + vocal_results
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
                            result=results[0] if results else None,
                            results=results,
                            finished_at=time.time(),
                        )

            self._start_audio_job(job, cancel, _run_generate)
            return self.state()

        if method == "style.capabilities":
            return self._get_reverse_capabilities(force=True)

        if method == "style.installTagger":
            with self._lock:
                models_dir = kit_service.sidecar_models_dir(self.manager)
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

            allow_fallback = bool(params.get("allow_fallback") or params.get("allowFallback"))
            if self.fixture_mode:
                eff_enabled["local-cli"] = False
                allow_fallback = True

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

            strict_onnx = (not self.fixture_mode) and (not allow_fallback)
            try:
                return analyze_reference_audio(
                    audio_path,
                    pipeline_config=pipeline_config,
                    models_dir=models_dir,
                    require_onnx=strict_onnx,
                    allow_fallback=allow_fallback,
                    auto_install_onnx=strict_onnx,
                    progress_cb=on_progress,
                )
            except OnnxTaggerRequiredError as exc:
                raise RuntimeError(f"[ONNX_TAGGER_REQUIRED] {exc}") from exc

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
            hissyfilter = _parse_optional_hissyfilter(params.get("hissyfilter"), preserve_zero=True)
            take_count_raw = params.get("take_count")
            take_count = int(take_count_raw) if take_count_raw not in (None, "") else 1
            take_count = max(1, min(2, take_count))
            fmt = str(params.get("format") or ("wav" if self.fixture_mode else "mp3")).lower()
            if self.fixture_mode:
                fmt = "wav"
            if fmt not in SUPPORTED_AUDIO_FORMATS:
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
                    "hissyfilter": hissyfilter,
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
                        if rec is None:
                            break
                        rec["qa"] = self._compute_track_qa(rec, recipe)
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

        if method == "engine.upgrade":
            with_audio_encoder = bool(params.get("with_audio_encoder", False))
            with self._lock:
                pypi_mirror = str(params.get("pypi_mirror") or self.settings.get("pypi_mirror") or "tsinghua")
                source = str(params.get("source") or self.settings.get("model_source") or "auto")
                precision = self.settings.get("precision") or None
                staged = bool(self.settings.get("staged", False))
            if not self._engine_op_lock.acquire(blocking=False):
                raise AceMusicError(
                    "Another engine upgrade or addon installation is already in progress. Please wait."
                )
            try:
                if self.fixture_mode:
                    with self._lock:
                        self._fixture_engine_version = "0.4.1-fixture"
                        if with_audio_encoder:
                            self._fixture_audio_encoder_ready = True
                            self._fixture_hissyfilter_ready = True
                    return {"version": "0.4.1-fixture", "state": self.state()}
                job, _cancel = self._create_job("upgrade", "Upgrading acemusic engine")
                try:
                    svc = self.manager.service_status()
                    was_running = bool(svc.get("running"))
                    was_managed = bool(self.manager.owns_service)
                    if was_running:
                        self._update_job(job["id"], message="Stopping running ACE Music service before upgrade ...")
                        self.manager.stop_service()

                    self._update_job(job["id"], message="Installing acemusic ...")
                    self.manager.install_binary(
                        force=True,
                        progress_cb=lambda m: self._update_job(job["id"], message=m),
                    )
                    self._update_job(job["id"], message="Updating Python & GPU runtime ...")
                    self.manager.setup_runtime(
                        pypi_mirror=pypi_mirror,
                        progress_cb=lambda m: self._update_job(job["id"], message=m),
                    )
                    if with_audio_encoder:
                        self._update_job(job["id"], message="Installing Audio Encoder & Hissyfilter ...")
                        self.manager.install_audio_encoder(
                            source=source,
                            progress_cb=lambda m: self._update_job(job["id"], message=m),
                        )
                    self.manager.invalidate_addons_cache()
                    ver = self.manager.binary_version(refresh=True)
                    if was_running:
                        self._update_job(job["id"], message="Restarting ACE Music service ...")
                        self.manager.start_service(
                            precision=precision,
                            staged=staged,
                            managed=was_managed or True,
                        )
                    self._update_job(
                        job["id"],
                        status="complete",
                        message=f"Engine upgraded to {ver or 'latest'}",
                        finished_at=time.time(),
                    )
                    return {"version": ver, "state": self.state()}
                except Exception as exc:
                    self._update_job(job["id"], status="failed", error=str(exc), finished_at=time.time())
                    raise
            finally:
                self._engine_op_lock.release()

        if method == "engine.installAudioEncoder":
            with self._lock:
                source = str(params.get("source") or self.settings.get("model_source") or "auto")
                precision = self.settings.get("precision") or None
                staged = bool(self.settings.get("staged", False))
            if not self._engine_op_lock.acquire(blocking=False):
                raise AceMusicError(
                    "Another engine upgrade or addon installation is already in progress. Please wait."
                )
            try:
                if self.fixture_mode:
                    with self._lock:
                        self._fixture_audio_encoder_ready = True
                        self._fixture_hissyfilter_ready = True
                    return {
                        "addons": self._engine_capabilities(),
                        "restart_required": False,
                        "state": self.state(),
                    }
                job, _cancel = self._create_job("addon", "Installing Audio Encoder & Hissyfilter")
                try:
                    svc = self.manager.service_status()
                    was_running = bool(svc.get("running"))
                    was_managed = bool(self.manager.owns_service)
                    addons = self.manager.install_audio_encoder(
                        source=source,
                        progress_cb=lambda m: self._update_job(job["id"], message=m),
                    )
                    self.manager.invalidate_addons_cache()
                    restart_required = False
                    if was_running:
                        if was_managed:
                            self._update_job(
                                job["id"],
                                message="Restarting ACE Music service to load Audio Encoder & Hissyfilter ...",
                            )
                            self.manager.stop_service()
                            self.manager.start_service(
                                precision=precision,
                                staged=staged,
                                managed=True,
                            )
                        else:
                            restart_required = True
                    self._update_job(
                        job["id"],
                        status="complete",
                        message=(
                            "Audio Encoder & Hissyfilter installed (restart external service to reload)"
                            if restart_required
                            else "Audio Encoder & Hissyfilter installed"
                        ),
                        finished_at=time.time(),
                    )
                    return {
                        "addons": addons,
                        "restart_required": restart_required,
                        "state": self.state(),
                    }
                except Exception as exc:
                    self._update_job(job["id"], status="failed", error=str(exc), finished_at=time.time())
                    raise
            finally:
                self._engine_op_lock.release()

        if method == "track.replaceSection":
            track_id = str(params.get("track_id") or "").strip()
            if not track_id:
                raise AceMusicError("track_id is required for track.replaceSection")

            start_raw = params.get("start_seconds")
            end_raw = params.get("end_seconds")
            if start_raw in (None, "") or end_raw in (None, ""):
                raise ValueError("start_seconds and end_seconds are required for track.replaceSection")
            start_seconds = float(start_raw)
            end_seconds = float(end_raw)
            if not math.isfinite(start_seconds) or start_seconds < 0.0:
                raise ValueError(f"start_seconds must be a finite number >= 0, got {start_raw!r}")
            if not math.isfinite(end_seconds) or end_seconds < start_seconds:
                raise ValueError(f"end_seconds ({end_raw!r}) must be finite and >= start_seconds ({start_raw!r})")

            length_raw = params.get("length_seconds")
            length_seconds: float | None = None
            if length_raw not in (None, ""):
                length_seconds = float(length_raw)
                if not math.isfinite(length_seconds) or length_seconds < 0.0:
                    raise ValueError(f"length_seconds must be finite and >= 0, got {length_raw!r}")

            if start_seconds == end_seconds and (length_seconds is None or length_seconds <= 0.0):
                raise ValueError("When start_seconds == end_seconds (insert mode), length_seconds must be > 0")

            if (length_seconds is None or length_seconds > 0.0) and start_seconds <= 0.0:
                raise ValueError("start_seconds must be > 0 when generating new frames (replace or insert)")

            with self._lock:
                parent = next((dict(t) for t in self.tracks if t.get("id") == track_id), None)
            if parent is None:
                raise AceMusicError(f"Track not found: {track_id}")
            parent_session_id = str(parent.get("session_id") or "").strip()
            if not self.fixture_mode and not parent_session_id:
                raise AceMusicError(
                    "Parent track does not have a session_id; section edit requires an engine session (or encode it first)."
                )

            lyrics = str(params["lyrics"]) if params.get("lyrics") is not None else None
            caption = str(params["caption"]) if params.get("caption") is not None else None
            next_line = int(params["next_line"]) if params.get("next_line") not in (None, "") else None
            base_seed = int(params["seed"]) if params.get("seed") not in (None, "") else None
            hissyfilter = _parse_optional_hissyfilter(params.get("hissyfilter"), preserve_zero=True)
            take_count_raw = params.get("take_count")
            take_count = max(1, min(2, int(take_count_raw) if take_count_raw not in (None, "") else 1))
            fmt = str(params.get("format") or ("wav" if self.fixture_mode else "mp3")).lower()
            if self.fixture_mode:
                fmt = "wav"
            elif fmt not in SUPPORTED_AUDIO_FORMATS:
                fmt = "mp3"

            if length_seconds is not None and length_seconds == 0.0:
                take_variant = "cut"
                mode_tag = f"Cut {_fmt_mmss(start_seconds)}–{_fmt_mmss(end_seconds)}"
            elif start_seconds == end_seconds:
                take_variant = "insert"
                mode_tag = f"Insert @{_fmt_mmss(start_seconds)}"
            else:
                take_variant = "replace"
                mode_tag = f"Replace {_fmt_mmss(start_seconds)}–{_fmt_mmss(end_seconds)}"

            section_edit_meta: dict[str, Any] = {
                "start": round(start_seconds, 2),
                "end": round(end_seconds, 2),
                "length": round(length_seconds, 2) if length_seconds is not None else None,
            }
            raw_parent_title = str(parent.get("base_title") or parent.get("title") or "Track").strip()
            parent_title = (
                re.sub(
                    r"(?:\s*(?:·\s*Take\s+[A-Z0-9]+|\((?:Retake|Score Retake|Replace|Insert|Cut|Rerender)[^)]*\)))+$",
                    "",
                    raw_parent_title,
                ).strip()
                or "Track"
            )
            base_edit_title = f"{parent_title} ({mode_tag})"
            batch_id = uuid.uuid4().hex[:12]
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            labels = ["Take A", "Take B"]
            job_label = f"{base_edit_title} (×{take_count})" if take_count > 1 else base_edit_title
            job, cancel = self._create_job(
                "replace_section",
                job_label,
                {
                    "batch_id": batch_id,
                    "parent_track_id": parent["id"],
                    "take_variant": take_variant,
                    "section_edit": section_edit_meta,
                    "take_count": take_count,
                },
            )
            recipe = parent.get("recipe")
            parent_duration = float(parent.get("duration_seconds") or parent.get("duration") or 60.0)

            def _render_section_take(idx: int) -> dict[str, Any] | None:
                t0 = time.monotonic()
                new_track_id = uuid.uuid4().hex[:12]
                take_label = labels[idx] if idx < len(labels) else f"Take {idx + 1}"
                take_seed = (
                    (base_seed if idx == 0 else base_seed + 101 * idx)
                    if (base_seed is not None and base_seed >= 0)
                    else secrets.randbits(31)
                )
                suffix = f"_take{chr(65 + idx)}" if take_count > 1 else ""
                filename = f"{ts}_{_slugify(parent_title)}_{take_variant}{suffix}_{new_track_id[:6]}.{fmt}"
                out_path = self.manager.paths.tracks_dir / filename
                take_title = base_edit_title if take_count == 1 else f"{base_edit_title} · {take_label}"

                if self.fixture_mode:
                    self._update_job(
                        job["id"],
                        message=f"Section {take_variant} {take_label} ({idx + 1}/{take_count}) ...",
                        progress=_job_progress("render", start_seconds, parent_duration, take=idx + 1),
                    )
                    time.sleep(0.15)
                    if cancel.is_set():
                        return None
                    parent_audio = Path(str(parent.get("audio_path") or ""))
                    actual_dur = _generate_fixture_section_wav(
                        parent_audio,
                        out_path,
                        start_seconds=start_seconds,
                        end_seconds=end_seconds,
                        length_seconds=length_seconds,
                        bpm=int(parent.get("bpm") or 108),
                        variant=idx,
                        seed=take_seed,
                    )
                    elapsed = time.monotonic() - t0
                    return {
                        "id": new_track_id,
                        "batch_id": batch_id,
                        "take_index": idx,
                        "take_count": take_count,
                        "take_label": take_label,
                        "take_variant": take_variant,
                        "take_strategy": "section_edit",
                        "section_edit": section_edit_meta,
                        "creation_mode": parent.get("creation_mode") or "instrumental",
                        "user_direction": parent.get("user_direction") or "",
                        "parent_track_id": parent["id"],
                        "session_id": f"fixture-section-{uuid.uuid4().hex[:8]}",
                        "title": take_title,
                        "base_title": base_edit_title,
                        "prompt": caption if caption is not None else (parent.get("prompt") or ""),
                        "lyrics": lyrics if lyrics is not None else (parent.get("lyrics") or ""),
                        "instrumental": bool(parent.get("instrumental", True)),
                        "genre_key": parent.get("genre_key") or "custom",
                        "template_id": parent.get("template_id"),
                        "audio_path": str(out_path),
                        "filename": out_path.name,
                        "format": "wav",
                        "duration": round(actual_dur, 2),
                        "duration_seconds": round(actual_dur, 2),
                        "elapsed_seconds": round(elapsed, 2),
                        "bpm": parent.get("bpm") or 108,
                        "keyscale": parent.get("keyscale") or "C major",
                        "timesignature": parent.get("timesignature") or 4,
                        "seed": take_seed,
                        "hissyfilter": hissyfilter,
                        "plan": parent.get("plan") or {},
                        "score_abc": parent.get("score_abc"),
                        "score_path": None,
                        "favorite": False,
                        "created_at": datetime.now().isoformat(timespec="seconds"),
                    }

                def _on_sec_event(ev: dict[str, Any]) -> None:
                    stage = ev.get("stage")
                    prefix = f"[{take_label} {idx + 1}/{take_count}] " if take_count > 1 else ""
                    if stage == "queued":
                        self._update_job(job["id"], progress=_job_progress("queued", take=idx + 1), message=f"{prefix}Waiting for GPU queue ...")
                    elif stage in ("planning", "score", "render"):
                        self._update_job(job["id"], progress=_job_progress(stage, start_seconds, parent_duration, take=idx + 1, bars=ev.get("bars")))
                    elif stage == "plan" and isinstance(ev.get("plan"), dict):
                        self._update_job(job["id"], plan=ev["plan"], message=f"{prefix}Section plan ready ...")
                    elif stage == "audio":
                        rendered = float(ev.get("rendered_seconds") or 0.0)
                        tgt = float(ev.get("target_seconds") or parent_duration)
                        self._update_job(
                            job["id"],
                            progress=_job_progress("render", rendered, tgt, take=idx + 1),
                            message=f"{prefix}Rendering section {rendered:.1f}s / {tgt:.0f}s ...",
                        )

                res = self.manager.replace_section(
                    parent_session_id,
                    start_seconds,
                    end_seconds,
                    out_path,
                    length_seconds=length_seconds,
                    lyrics=lyrics,
                    caption=caption,
                    next_line=next_line,
                    seed=take_seed,
                    hissyfilter=hissyfilter,
                    audio_format=fmt,
                    target_duration=parent_duration,
                    progress_callback=lambda m: self._update_job(job["id"], message=m),
                    event_cb=_on_sec_event,
                    cancel_event=cancel,
                    extra_meta={"parent_track_id": parent["id"], "take_variant": take_variant, "title": take_title},
                )
                elapsed = time.monotonic() - t0
                res_plan = res.plan or parent.get("plan") or {}
                return {
                    "id": new_track_id,
                    "batch_id": batch_id,
                    "take_index": idx,
                    "take_count": take_count,
                    "take_label": take_label,
                    "take_variant": take_variant,
                    "take_strategy": "section_edit",
                    "section_edit": section_edit_meta,
                    "creation_mode": parent.get("creation_mode") or "instrumental",
                    "user_direction": parent.get("user_direction") or "",
                    "parent_track_id": parent["id"],
                    "session_id": res.session_id,
                    "title": take_title,
                    "base_title": base_edit_title,
                    "prompt": caption if caption is not None else (parent.get("prompt") or ""),
                    "lyrics": lyrics if lyrics is not None else (parent.get("lyrics") or ""),
                    "instrumental": bool(parent.get("instrumental", True)),
                    "genre_key": parent.get("genre_key") or "custom",
                    "template_id": parent.get("template_id"),
                    "audio_path": str(res.output_path),
                    "filename": res.output_path.name,
                    "format": res.audio_format,
                    "duration": round(float(res.duration_seconds), 2) if res.duration_seconds else parent.get("duration"),
                    "duration_seconds": round(float(res.duration_seconds), 2) if res.duration_seconds is not None else parent.get("duration_seconds"),
                    "elapsed_seconds": round(float(res.elapsed_seconds or elapsed), 2),
                    "bpm": res_plan.get("bpm") or parent.get("bpm"),
                    "keyscale": res_plan.get("keyscale") or parent.get("keyscale"),
                    "timesignature": res_plan.get("timesignature") or parent.get("timesignature") or 4,
                    "seed": res.seed if res.seed is not None else take_seed,
                    "hissyfilter": hissyfilter,
                    "plan": res_plan,
                    "score_abc": res.score_abc if res.score_abc is not None else parent.get("score_abc"),
                    "score_path": str(res.score_path) if res.score_path else None,
                    "favorite": False,
                    "created_at": datetime.now().isoformat(timespec="seconds"),
                }

            def _run_replace() -> None:
                results: list[dict[str, Any]] = []
                try:
                    for idx in range(take_count):
                        if cancel.is_set():
                            break
                        rec = _render_section_take(idx)
                        if rec is None:
                            break
                        rec["qa"] = self._compute_track_qa(rec, recipe)
                        results.append(rec)
                        with self._lock:
                            insert_pos = min(len(results) - 1, len(self.tracks))
                            self.tracks.insert(insert_pos, {**rec, "recipe": recipe} if recipe else rec)
                            self._save_tracks()
                    if cancel.is_set():
                        self._update_job(job["id"], status="cancelled", error=None, message="Cancelled", result=results[0] if results else None, results=results, finished_at=time.time())
                    else:
                        self._update_job(job["id"], status="complete", message=f"Saved {len(results)} section edit(s)", result=results[0] if results else None, results=results, finished_at=time.time())
                except Exception as exc:
                    if cancel.is_set():
                        self._update_job(job["id"], status="cancelled", error=None, message="Cancelled", result=results[0] if results else None, results=results, finished_at=time.time())
                    else:
                        self._update_job(job["id"], status="failed", error=str(exc), finished_at=time.time())

            self._start_audio_job(job, cancel, _run_replace)
            return {"job_id": job["id"]}

        if method == "track.rerender":
            track_id = str(params.get("track_id") or "").strip()
            if not track_id:
                raise AceMusicError("track_id is required for track.rerender")

            strength_raw = params.get("strength")
            strength: float | None = None
            if strength_raw not in (None, ""):
                s_val = float(strength_raw)
                if not math.isfinite(s_val) or s_val <= 0.0 or s_val > 1.0:
                    raise ValueError(f"strength must be a finite number in (0.0, 1.0], got {strength_raw!r}")
                strength = s_val

            with self._lock:
                parent = next((dict(t) for t in self.tracks if t.get("id") == track_id), None)
            if parent is None:
                raise AceMusicError(f"Track not found: {track_id}")
            parent_session_id = str(parent.get("session_id") or "").strip()
            if not self.fixture_mode and not parent_session_id:
                raise AceMusicError(
                    "Parent track does not have a session_id; rerender requires an engine session (or encode it first)."
                )

            caption = str(params["caption"]) if params.get("caption") is not None else None
            lyrics = str(params["lyrics"]) if params.get("lyrics") is not None else None
            base_seed = int(params["seed"]) if params.get("seed") not in (None, "") else None
            hissyfilter = _parse_optional_hissyfilter(params.get("hissyfilter"), preserve_zero=True)
            take_count_raw = params.get("take_count")
            take_count = max(1, min(2, int(take_count_raw) if take_count_raw not in (None, "") else 1))
            fmt = str(params.get("format") or ("wav" if self.fixture_mode else "mp3")).lower()
            if self.fixture_mode:
                fmt = "wav"
            elif fmt not in SUPPORTED_AUDIO_FORMATS:
                fmt = "mp3"

            raw_parent_title = str(parent.get("base_title") or parent.get("title") or "Track").strip()
            parent_title = (
                re.sub(
                    r"(?:\s*(?:·\s*Take\s+[A-Z0-9]+|\((?:Retake|Score Retake|Replace|Insert|Cut|Rerender)[^)]*\)))+$",
                    "",
                    raw_parent_title,
                ).strip()
                or "Track"
            )
            str_label = f" {int(round(strength * 100))}%" if strength is not None else ""
            base_rr_title = f"{parent_title} (Rerender{str_label})"
            batch_id = uuid.uuid4().hex[:12]
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            labels = ["Take A", "Take B"]
            job_label = f"{base_rr_title} (×{take_count})" if take_count > 1 else base_rr_title
            job, cancel = self._create_job(
                "rerender",
                job_label,
                {
                    "batch_id": batch_id,
                    "parent_track_id": parent["id"],
                    "rerender_strength": strength,
                    "take_count": take_count,
                },
            )
            recipe = parent.get("recipe")
            parent_duration = float(parent.get("duration_seconds") or parent.get("duration") or 60.0)

            def _render_rerender_take(idx: int) -> dict[str, Any] | None:
                t0 = time.monotonic()
                new_track_id = uuid.uuid4().hex[:12]
                take_label = labels[idx] if idx < len(labels) else f"Take {idx + 1}"
                take_seed = (
                    (base_seed if idx == 0 else base_seed + 101 * idx)
                    if (base_seed is not None and base_seed >= 0)
                    else secrets.randbits(31)
                )
                suffix = f"_take{chr(65 + idx)}" if take_count > 1 else ""
                filename = f"{ts}_{_slugify(parent_title)}_rerender{suffix}_{new_track_id[:6]}.{fmt}"
                out_path = self.manager.paths.tracks_dir / filename
                take_title = base_rr_title if take_count == 1 else f"{base_rr_title} · {take_label}"

                if self.fixture_mode:
                    self._update_job(
                        job["id"],
                        message=f"Rerendering {take_label} ({idx + 1}/{take_count}) ...",
                        progress=_job_progress("render", 0.0, parent_duration, take=idx + 1),
                    )
                    time.sleep(0.15)
                    if cancel.is_set():
                        return None
                    actual_dur = _generate_fixture_wav(
                        out_path,
                        duration=min(max(1.5, parent_duration), 4.0),
                        bpm=int(parent.get("bpm") or 108),
                        variant=(idx + 1) % 2,
                    )
                    elapsed = time.monotonic() - t0
                    return {
                        "id": new_track_id,
                        "batch_id": batch_id,
                        "take_index": idx,
                        "take_count": take_count,
                        "take_label": take_label,
                        "take_variant": "rerender",
                        "take_strategy": "rerender",
                        "rerender_strength": strength,
                        "creation_mode": parent.get("creation_mode") or "instrumental",
                        "user_direction": parent.get("user_direction") or "",
                        "parent_track_id": parent["id"],
                        "session_id": f"fixture-rerender-{uuid.uuid4().hex[:8]}",
                        "title": take_title,
                        "base_title": base_rr_title,
                        "prompt": caption if caption is not None else (parent.get("prompt") or ""),
                        "lyrics": lyrics if lyrics is not None else (parent.get("lyrics") or ""),
                        "instrumental": bool(parent.get("instrumental", True)),
                        "genre_key": parent.get("genre_key") or "custom",
                        "template_id": parent.get("template_id"),
                        "audio_path": str(out_path),
                        "filename": out_path.name,
                        "format": "wav",
                        "duration": round(actual_dur, 2),
                        "duration_seconds": round(actual_dur, 2),
                        "elapsed_seconds": round(elapsed, 2),
                        "bpm": parent.get("bpm") or 108,
                        "keyscale": parent.get("keyscale") or "C major",
                        "timesignature": parent.get("timesignature") or 4,
                        "seed": take_seed,
                        "hissyfilter": hissyfilter,
                        "plan": parent.get("plan") or {},
                        "score_abc": parent.get("score_abc"),
                        "score_path": None,
                        "favorite": False,
                        "created_at": datetime.now().isoformat(timespec="seconds"),
                    }

                def _on_rr_event(ev: dict[str, Any]) -> None:
                    stage = ev.get("stage")
                    prefix = f"[{take_label} {idx + 1}/{take_count}] " if take_count > 1 else ""
                    if stage == "queued":
                        self._update_job(job["id"], progress=_job_progress("queued", take=idx + 1), message=f"{prefix}Waiting for GPU queue ...")
                    elif stage in ("planning", "score", "render"):
                        self._update_job(job["id"], progress=_job_progress(stage, 0.0, parent_duration, take=idx + 1, bars=ev.get("bars")))
                    elif stage == "audio":
                        rendered = float(ev.get("rendered_seconds") or 0.0)
                        tgt = float(ev.get("target_seconds") or parent_duration)
                        self._update_job(
                            job["id"],
                            progress=_job_progress("render", rendered, tgt, take=idx + 1),
                            message=f"{prefix}Rerendering audio {rendered:.1f}s / {tgt:.0f}s ...",
                        )

                res = self.manager.rerender_session(
                    parent_session_id,
                    out_path,
                    strength=strength,
                    seed=take_seed,
                    caption=caption,
                    lyrics=lyrics,
                    hissyfilter=hissyfilter,
                    audio_format=fmt,
                    target_duration=parent_duration,
                    progress_callback=lambda m: self._update_job(job["id"], message=m),
                    event_cb=_on_rr_event,
                    cancel_event=cancel,
                    extra_meta={"parent_track_id": parent["id"], "rerender_strength": strength, "title": take_title},
                )
                elapsed = time.monotonic() - t0
                res_plan = res.plan or parent.get("plan") or {}
                return {
                    "id": new_track_id,
                    "batch_id": batch_id,
                    "take_index": idx,
                    "take_count": take_count,
                    "take_label": take_label,
                    "take_variant": "rerender",
                    "take_strategy": "rerender",
                    "rerender_strength": strength,
                    "creation_mode": parent.get("creation_mode") or "instrumental",
                    "user_direction": parent.get("user_direction") or "",
                    "parent_track_id": parent["id"],
                    "session_id": res.session_id,
                    "title": take_title,
                    "base_title": base_rr_title,
                    "prompt": caption if caption is not None else (parent.get("prompt") or ""),
                    "lyrics": lyrics if lyrics is not None else (parent.get("lyrics") or ""),
                    "instrumental": bool(parent.get("instrumental", True)),
                    "genre_key": parent.get("genre_key") or "custom",
                    "template_id": parent.get("template_id"),
                    "audio_path": str(res.output_path),
                    "filename": res.output_path.name,
                    "format": res.audio_format,
                    "duration": round(float(res.duration_seconds), 2) if res.duration_seconds else parent.get("duration"),
                    "duration_seconds": round(float(res.duration_seconds), 2) if res.duration_seconds is not None else parent.get("duration_seconds"),
                    "elapsed_seconds": round(float(res.elapsed_seconds or elapsed), 2),
                    "bpm": res_plan.get("bpm") or parent.get("bpm"),
                    "keyscale": res_plan.get("keyscale") or parent.get("keyscale"),
                    "timesignature": res_plan.get("timesignature") or parent.get("timesignature") or 4,
                    "seed": res.seed if res.seed is not None else take_seed,
                    "hissyfilter": hissyfilter,
                    "plan": res_plan,
                    "score_abc": res.score_abc if res.score_abc is not None else parent.get("score_abc"),
                    "score_path": str(res.score_path) if res.score_path else None,
                    "favorite": False,
                    "created_at": datetime.now().isoformat(timespec="seconds"),
                }

            def _run_rerender() -> None:
                results: list[dict[str, Any]] = []
                try:
                    for idx in range(take_count):
                        if cancel.is_set():
                            break
                        rec = _render_rerender_take(idx)
                        if rec is None:
                            break
                        rec["qa"] = self._compute_track_qa(rec, recipe)
                        results.append(rec)
                        with self._lock:
                            insert_pos = min(len(results) - 1, len(self.tracks))
                            self.tracks.insert(insert_pos, {**rec, "recipe": recipe} if recipe else rec)
                            self._save_tracks()
                    if cancel.is_set():
                        self._update_job(job["id"], status="cancelled", error=None, message="Cancelled", result=results[0] if results else None, results=results, finished_at=time.time())
                    else:
                        self._update_job(job["id"], status="complete", message=f"Saved {len(results)} rerender(s)", result=results[0] if results else None, results=results, finished_at=time.time())
                except Exception as exc:
                    if cancel.is_set():
                        self._update_job(job["id"], status="cancelled", error=None, message="Cancelled", result=results[0] if results else None, results=results, finished_at=time.time())
                    else:
                        self._update_job(job["id"], status="failed", error=str(exc), finished_at=time.time())

            self._start_audio_job(job, cancel, _run_rerender)
            return {"job_id": job["id"]}

        if method == "track.encodeUpload":
            raw_path = str(params.get("audio_path") or "").strip()
            src_path = Path(raw_path).expanduser().resolve() if raw_path else None
            if src_path is None or not src_path.is_file():
                raise AceMusicError(f"Audio file not found: {raw_path}")
            title = str(params.get("title") or "").strip() or src_path.stem
            caption = str(params.get("caption") or "").strip()
            lyrics = str(params.get("lyrics") or "")

            track_id = uuid.uuid4().hex[:12]
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            if self.fixture_mode:
                dest_path = self.manager.paths.tracks_dir / f"{ts}_{_slugify(title)}_encoded_{track_id[:6]}.wav"
                dur = 0.0
                if src_path.suffix.lower() == ".wav":
                    try:
                        with wave.open(str(src_path), "rb") as rf:
                            sr = rf.getframerate()
                            nf = rf.getnframes()
                            if sr > 0 and nf > 0:
                                dur = round(nf / sr, 2)
                    except Exception:
                        dur = 0.0
                if dur > 0.0:
                    dest_path.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src_path, dest_path)
                else:
                    dur = round(_generate_fixture_wav(dest_path, duration=4.0), 2)
                frames = int(round(dur * _ACEMUSIC_LATENT_FRAME_RATE))
                track_dur = round(frames / _ACEMUSIC_LATENT_FRAME_RATE, 2)
                session_id = f"fixture-enc-{uuid.uuid4().hex[:8]}"
                enc_info = {"frames": frames, "seconds": 0.1, "session_id": session_id}
                rec: dict[str, Any] = {
                    "id": track_id,
                    "session_id": session_id,
                    "encoded": True,
                    "encode_frames": frames,
                    "take_index": 0,
                    "take_count": 1,
                    "take_label": "Encoded",
                    "take_variant": "encoded",
                    "take_strategy": "encode",
                    "creation_mode": "vocal" if lyrics.strip() else "instrumental",
                    "title": title,
                    "base_title": title,
                    "prompt": caption,
                    "lyrics": lyrics,
                    "instrumental": not bool(lyrics.strip()),
                    "genre_key": "custom",
                    "audio_path": str(dest_path),
                    "filename": dest_path.name,
                    "format": "wav",
                    "duration": track_dur,
                    "duration_seconds": track_dur,
                    "elapsed_seconds": 0.1,
                    "bpm": None,
                    "keyscale": None,
                    "timesignature": 4,
                    "seed": None,
                    "plan": {},
                    "score_abc": None,
                    "score_path": None,
                    "favorite": False,
                    "created_at": datetime.now().isoformat(timespec="seconds"),
                }
                with self._lock:
                    self.tracks.insert(0, rec)
                    self._save_tracks()
                return {"track": rec, "encode": enc_info, "state": self.state()}

            uploaded = self.manager.upload_audio(src_path)
            session_id = uploaded["session_id"]
            if title or caption or lyrics:
                self.manager.update_song_meta(
                    session_id,
                    title=title or None,
                    caption=caption or None,
                    lyrics=lyrics if lyrics else None,
                )
            enc_info = self.manager.encode_session(session_id)
            ext = src_path.suffix.lower() or ".wav"
            dest_path = self.manager.paths.tracks_dir / f"{ts}_{_slugify(title)}_encoded_{track_id[:6]}{ext}"
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_path, dest_path)

            dur: float | None = None
            raw_frames = enc_info.get("frames")
            if isinstance(raw_frames, (int, float)) and not isinstance(raw_frames, bool):
                f_val = float(raw_frames)
                if math.isfinite(f_val) and f_val > 0.0:
                    dur = round(f_val / _ACEMUSIC_LATENT_FRAME_RATE, 2)
            if dur is None:
                for fallback_val in (uploaded.get("seconds"), uploaded.get("duration")):
                    if fallback_val not in (None, ""):
                        try:
                            fv = float(fallback_val)
                            if math.isfinite(fv) and fv > 0.0:
                                dur = round(fv, 2)
                                break
                        except (TypeError, ValueError):
                            pass
            if dur is None:
                try:
                    from .video_export import _probe_audio_duration

                    probed = _probe_audio_duration(dest_path)
                    if math.isfinite(probed) and probed > 0.0:
                        dur = round(probed, 2)
                except Exception:
                    pass

            elapsed_enc: float | None = None
            raw_elapsed = enc_info.get("seconds")
            if raw_elapsed not in (None, ""):
                try:
                    ev = float(raw_elapsed)
                    if math.isfinite(ev) and ev >= 0.0:
                        elapsed_enc = round(ev, 2)
                except (TypeError, ValueError):
                    pass

            rec = {
                "id": track_id,
                "session_id": session_id,
                "encoded": True,
                "encode_frames": enc_info.get("frames"),
                "take_index": 0,
                "take_count": 1,
                "take_label": "Encoded",
                "take_variant": "encoded",
                "take_strategy": "encode",
                "creation_mode": "vocal" if lyrics.strip() else "instrumental",
                "title": title,
                "base_title": title,
                "prompt": caption,
                "lyrics": lyrics,
                "instrumental": not bool(lyrics.strip()),
                "genre_key": "custom",
                "audio_path": str(dest_path),
                "filename": dest_path.name,
                "format": ext.lstrip(".") or "wav",
                "duration": dur,
                "duration_seconds": dur,
                "elapsed_seconds": elapsed_enc,
                "bpm": None,
                "keyscale": None,
                "timesignature": 4,
                "seed": None,
                "plan": {},
                "score_abc": None,
                "score_path": None,
                "favorite": False,
                "created_at": datetime.now().isoformat(timespec="seconds"),
            }
            with self._lock:
                self.tracks.insert(0, rec)
                self._save_tracks()
            return {"track": rec, "encode": enc_info, "state": self.state()}

        if method == "track.exportVideo":
            track_id = str(params.get("track_id") or "").strip()
            if not track_id:
                raise AceMusicError("track_id is required for track.exportVideo")
            with self._lock:
                track = next((dict(t) for t in self.tracks if t.get("id") == track_id), None)
            if track is None:
                raise AceMusicError(f"Track not found: {track_id}")
            audio_path = Path(str(track.get("audio_path") or "")).expanduser().resolve()
            if not audio_path.is_file():
                raise AceMusicError(f"Track audio file not found: {audio_path}")

            try:
                from .video_export import SUPPORTED_RESOLUTIONS, SUPPORTED_STYLES
            except ImportError:
                SUPPORTED_STYLES = ("waveform", "spectrum", "black")
                SUPPORTED_RESOLUTIONS = ("1280x720", "1920x1080")

            style = str(params.get("style") or "waveform").strip() or "waveform"
            resolution = str(params.get("resolution") or "1280x720").strip() or "1280x720"
            if style not in SUPPORTED_STYLES:
                raise ValueError(
                    f"Unsupported video export style {style!r}. "
                    f"Supported styles: {', '.join(SUPPORTED_STYLES)}."
                )
            if resolution not in SUPPORTED_RESOLUTIONS:
                raise ValueError(
                    f"Unsupported video export resolution {resolution!r}. "
                    f"Supported resolutions: {', '.join(SUPPORTED_RESOLUTIONS)}."
                )

            raw_out = str(params.get("output_path") or "").strip()
            if raw_out:
                output_path = Path(raw_out).expanduser().resolve()
            else:
                output_path = self.manager.paths.outputs_dir / "videos" / f"{audio_path.stem}_{style}.mp4"
            if output_path.exists() and output_path.is_dir():
                raise ValueError(f"Output path must be a file path, not a directory: {output_path}")
            output_path.parent.mkdir(parents=True, exist_ok=True)
            track_title = str(track.get("title") or audio_path.stem)
            track_subtitle = str(track.get("prompt") or "")[:96]
            fallback_dur = float(track.get("duration_seconds") or track.get("duration") or 0.0)

            try:
                from .video_export import export_track_mp4

                res = export_track_mp4(
                    audio_path,
                    output_path,
                    style=style,
                    resolution=resolution,
                    title=track_title,
                    subtitle=track_subtitle,
                )
                video_file = Path(str(res.get("video_path") or output_path))
                return {
                    "video_path": str(video_file),
                    "style": str(res.get("style") or style),
                    "resolution": str(res.get("resolution") or resolution),
                    "duration_seconds": float(res.get("duration_seconds") or fallback_dur),
                    "size_bytes": int(res.get("size_bytes") or (video_file.stat().st_size if video_file.is_file() else 0)),
                }
            except (ImportError, RuntimeError) as exc:
                if not self.fixture_mode:
                    raise AceMusicError(f"Video export failed: {exc}") from exc
                # Clean offline fallback only when video_export module or ffmpeg is absent in fixture mode
                stub_mp4 = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2mp41\x00\x00\x00\x08free"
                output_path.write_bytes(stub_mp4)
                return {
                    "video_path": str(output_path),
                    "style": style,
                    "resolution": resolution,
                    "duration_seconds": fallback_dur or 4.0,
                    "size_bytes": len(stub_mp4),
                }

        if method == "stems.status":
            track_id = str(params.get("track_id") or "").strip()
            stems_dir: Path | None = None
            if track_id:
                stems_dir = _safe_stems_dir(self.manager.paths.outputs_dir, track_id)
            if self.fixture_mode:
                with self._lock:
                    installed_models = list(self._fixture_stem_models)
                status_payload: dict[str, Any] = {
                    "engine_installed": True,
                    "installed_models": installed_models,
                    "catalog": _default_stem_catalog(installed_models),
                }
            else:
                status_payload = {
                    "engine_installed": False,
                    "installed_models": [],
                    "catalog": _default_stem_catalog([]),
                }
                try:
                    from .stems import get_stems_install_status

                    st = get_stems_install_status(self.manager.paths.models_dir)
                    if isinstance(st, dict):
                        installed_models = list(st.get("installed_models") or [])
                        status_payload = {
                            **st,
                            "engine_installed": bool(st.get("engine_installed") or st.get("ready") or st.get("available")),
                            "installed_models": installed_models,
                            "catalog": list(st.get("catalog") or []) or _default_stem_catalog(installed_models),
                        }
                except ImportError:
                    pass

            stems_list: list[dict[str, Any]] = []
            stems_model: str | None = None
            engine_status: dict[str, Any] | None = None
            if track_id and stems_dir is not None:
                stems_model, stems_list = _read_stems_dir(stems_dir)
                if not self.fixture_mode:
                    with self._lock:
                        tr = next((dict(t) for t in self.tracks if t.get("id") == track_id), None)
                    sess_id = str((tr or {}).get("session_id") or "").strip()
                    if sess_id:
                        try:
                            engine_status = self.manager.get_stems(sess_id, auto_start=False, timeout=5.0)
                        except Exception:
                            engine_status = None
            return {
                **status_payload,
                "track_id": track_id or None,
                "model": stems_model,
                "stems": stems_list,
                "engine_status": engine_status,
            }

        if method == "stems.installModel":
            model_id = str(params.get("model") or "htdemucs-6s").strip() or "htdemucs-6s"
            if self.fixture_mode:
                with self._lock:
                    if model_id not in self._fixture_stem_models:
                        self._fixture_stem_models.append(model_id)
                    installed_models = list(self._fixture_stem_models)
                return {
                    "installed": True,
                    "model": model_id,
                    "engine_installed": True,
                    "installed_models": installed_models,
                    "catalog": _default_stem_catalog(installed_models),
                    "state": self.state(),
                }
            job, cancel = self._create_job("stems", f"Installing stem model {model_id}")
            try:
                from .stems import install_stem_model

                res = install_stem_model(
                    kit_service.sidecar_models_dir(self.manager),
                    model_id=model_id,
                    progress_cb=lambda m: self._update_job(job["id"], message=m),
                    cancelled=cancel.is_set,
                )
                self.manager.invalidate_addons_cache()
                self._update_job(
                    job["id"],
                    status="complete",
                    message=f"Stem model {model_id} installed",
                    finished_at=time.time(),
                )
                payload = dict(res) if isinstance(res, dict) else {"installed": True, "model": model_id}
                payload["state"] = self.state()
                return payload
            except InterruptedError:
                self._update_job(job["id"], status="cancelled", message="Cancelled", finished_at=time.time())
                raise
            except Exception as exc:
                self._update_job(job["id"], status="failed", error=str(exc), finished_at=time.time())
                raise AceMusicError(f"Failed to install stem model {model_id}: {exc}") from exc

        if method == "stems.separate":
            track_id = str(params.get("track_id") or "").strip()
            if not track_id:
                raise AceMusicError("track_id is required for stems.separate")
            stems_dir = _safe_stems_dir(self.manager.paths.outputs_dir, track_id)
            with self._lock:
                track = next((dict(t) for t in self.tracks if t.get("id") == track_id), None)
            if track is None:
                raise AceMusicError(f"Track not found: {track_id}")
            model = str(params.get("model") or "htdemucs-6s").strip() or "htdemucs-6s"
            again = bool(params.get("again", False))

            with self._lock:
                if track_id in self._active_stems_tracks:
                    raise AceMusicError(f"Stem separation is already in progress for track {track_id}.")
                self._active_stems_tracks.add(track_id)

            try:
                if not again:
                    cached_model, cached_stems = _read_stems_dir(stems_dir)
                    if cached_stems and (cached_model is None or cached_model == model):
                        return {"track_id": track_id, "model": cached_model or model, "stems": cached_stems}

                if self.fixture_mode:
                    stems_dir.parent.mkdir(parents=True, exist_ok=True)
                    staging_dir = Path(tempfile.mkdtemp(dir=stems_dir.parent, prefix=f".{track_id}.staging."))
                    stem_names = (
                        ["drums", "bass", "other", "vocals"]
                        if model == "htdemucs"
                        else ["drums", "bass", "other", "vocals", "guitar", "piano"]
                    )
                    bpm_val = int(track.get("bpm") or 108)
                    stems_out: list[dict[str, Any]] = []
                    for name in stem_names:
                        stem_path = _safe_stem_file(stems_dir, name, "wav")
                        _, peak, rms = _generate_fixture_stem_wav(staging_dir / stem_path.name, name, duration=2.0, bpm=bpm_val)
                        stems_out.append(
                            {
                                "name": name,
                                "audio_path": str(stem_path),
                                "peak": peak,
                                "rms": rms,
                            }
                        )
                    (staging_dir / "stems.json").write_text(
                        json.dumps({"track_id": track_id, "model": model, "stems": stems_out}, ensure_ascii=False, indent=2),
                        encoding="utf-8",
                    )
                    _put_stems(staging_dir, stems_dir)
                    return {"track_id": track_id, "model": model, "stems": stems_out}

                job, cancel = self._create_job(
                    "stems_separate",
                    f"Separating stems ({model})",
                    {"track_id": track_id, "model": model},
                )
                try:
                    session_id = str(track.get("session_id") or "").strip()
                    if not session_id:
                        audio_p = Path(str(track.get("audio_path") or "")).expanduser().resolve()
                        if not audio_p.is_file():
                            raise AceMusicError("Track has no session_id and audio file is missing.")
                        uploaded = self.manager.upload_audio(audio_p)
                        session_id = uploaded["session_id"]
                        with self._lock:
                            for tr in self.tracks:
                                if tr.get("id") == track_id:
                                    tr["session_id"] = session_id
                                    break
                            self._save_tracks()

                    self.manager.start_stems(session_id, model=model)
                    deadline = time.monotonic() + 600.0
                    stem_names_found: list[str] = []
                    server_metrics: dict[str, tuple[float | None, float | None]] = {}
                    while True:
                        if self._shutting_down.is_set() or cancel.is_set():
                            try:
                                self.manager.cancel_stems(session_id)
                            except Exception:
                                pass
                            self._update_job(
                                job["id"],
                                status="cancelled",
                                message="Stem separation cancelled",
                                finished_at=time.time(),
                            )
                            raise AceMusicError("Stem separation cancelled")
                        if time.monotonic() > deadline:
                            raise AceMusicError(f"Timed out waiting for stem separation on session {session_id}")
                        st = self.manager.get_stems(session_id)
                        state_str = str(st.get("status") or "").lower()
                        if state_str in ("failed", "error", "cancelled", "canceled", "stopped"):
                            raise AceMusicError(f"Stem separation ended with status '{state_str}': {st.get('error', '')}")
                        if state_str not in ("running", "queued", "pending", "in_progress"):
                            _check_stems_last_attempt(st)
                        raw_stems = st.get("stems") or st.get("tracks") or []
                        if state_str in ("complete", "done", "ready") or (not state_str and raw_stems):
                            reported_model = str(st.get("model") or "").strip()
                            if reported_model and reported_model != model:
                                raise AceMusicError(
                                    f"Stem separation returned model {reported_model!r} instead of requested {model!r}."
                                )
                            for item in raw_stems:
                                if isinstance(item, str):
                                    stem_names_found.append(item)
                                elif isinstance(item, dict) and item.get("name"):
                                    s_name = str(item["name"])
                                    stem_names_found.append(s_name)
                                    s_peak: float | None = None
                                    s_rms: float | None = None
                                    if item.get("peak") not in (None, ""):
                                        try:
                                            pv = float(item["peak"])
                                            if math.isfinite(pv):
                                                s_peak = round(pv, 4)
                                        except (TypeError, ValueError):
                                            pass
                                    if item.get("rms") not in (None, ""):
                                        try:
                                            rv = float(item["rms"])
                                            if math.isfinite(rv):
                                                s_rms = round(rv, 4)
                                        except (TypeError, ValueError):
                                            pass
                                    server_metrics[s_name] = (s_peak, s_rms)
                            break
                        time.sleep(0.6)

                    if not stem_names_found:
                        stem_names_found = (
                            ["drums", "bass", "other", "vocals"]
                            if model == "htdemucs"
                            else ["drums", "bass", "other", "vocals", "guitar", "piano"]
                        )

                    validated_names: list[str] = []
                    for raw_name in stem_names_found:
                        clean_name = str(raw_name).strip()
                        _safe_stem_file(stems_dir, clean_name, "wav")
                        validated_names.append(clean_name)

                    stems_root = stems_dir.parent
                    stems_root.mkdir(parents=True, exist_ok=True)
                    staging_dir = Path(
                        tempfile.mkdtemp(dir=stems_root, prefix=f".{track_id}.staging.")
                    )
                    try:
                        stems_out = []
                        for name in validated_names:
                            if self._shutting_down.is_set() or cancel.is_set():
                                raise AceMusicError("Stem separation cancelled")
                            staged_dest = _safe_stem_file(staging_dir, name, "wav")
                            final_dest = _safe_stem_file(stems_dir, name, "wav")
                            self.manager.download_stem(session_id, name, staged_dest, audio_format="wav")
                            srv_peak, srv_rms = server_metrics.get(name, (None, None))
                            if srv_peak is not None and srv_rms is not None:
                                peak, rms = srv_peak, srv_rms
                            else:
                                _, calc_peak, calc_rms = _analyze_wav_metrics(staged_dest)
                                peak = srv_peak if srv_peak is not None else calc_peak
                                rms = srv_rms if srv_rms is not None else calc_rms
                            stems_out.append(
                                {
                                    "name": name,
                                    "audio_path": str(final_dest),
                                    "peak": peak,
                                    "rms": rms,
                                }
                            )
                        (staging_dir / "stems.json").write_text(
                            json.dumps({"track_id": track_id, "model": model, "stems": stems_out}, ensure_ascii=False, indent=2),
                            encoding="utf-8",
                        )
                        _put_stems(staging_dir, stems_dir)
                    finally:
                        if staging_dir.exists():
                            shutil.rmtree(staging_dir, ignore_errors=True)

                    self._update_job(
                        job["id"],
                        status="complete",
                        message=f"Separated {len(stems_out)} stems ({model})",
                        finished_at=time.time(),
                    )
                    return {"track_id": track_id, "model": model, "stems": stems_out}
                except Exception as exc:
                    if not (self._shutting_down.is_set() or cancel.is_set()):
                        self._update_job(job["id"], status="failed", error=str(exc), finished_at=time.time())
                    raise
            finally:
                with self._lock:
                    self._active_stems_tracks.discard(track_id)

        if method == "stems.saveMix":
            track_id = str(params.get("track_id") or "").strip()
            if not track_id:
                raise AceMusicError("track_id is required for stems.saveMix")
            stems_dir = _safe_stems_dir(self.manager.paths.outputs_dir, track_id)
            raw_tracks = params.get("tracks")
            if not isinstance(raw_tracks, list) or not raw_tracks:
                raise AceMusicError("tracks list is required for stems.saveMix")
            with self._lock:
                parent = next((dict(t) for t in self.tracks if t.get("id") == track_id), None)
            if parent is None:
                raise AceMusicError(f"Track not found: {track_id}")

            fmt = str(params.get("format") or ("wav" if self.fixture_mode else "mp3")).lower()
            if self.fixture_mode:
                fmt = "wav"
            elif fmt not in SUPPORTED_AUDIO_FORMATS:
                fmt = "mp3"

            _, existing_stems = _read_stems_dir(stems_dir)
            stem_by_name = {str(s["name"]): Path(str(s["audio_path"])) for s in existing_stems}

            mix_spec: list[dict[str, Any]] = []
            stem_files: list[tuple[Path, float]] = []
            for entry in raw_tracks:
                if not isinstance(entry, dict) or not entry.get("name"):
                    continue
                sname = str(entry["name"]).strip()
                raw_vol = entry.get("volume", 1.0)
                try:
                    vol = float(raw_vol)
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"Invalid stem volume for {sname!r}: {raw_vol!r}") from exc
                if not math.isfinite(vol) or vol < 0.0 or vol > 2.0:
                    raise ValueError(
                        f"Stem volume for {sname!r} must be a finite number in 0.0..2.0, got {raw_vol!r}"
                    )
                mix_spec.append({"name": sname, "volume": round(vol, 3)})
                if sname in stem_by_name and stem_by_name[sname].is_file():
                    stem_files.append((stem_by_name[sname], vol))

            if not mix_spec:
                raise AceMusicError("No valid stem tracks provided for stems.saveMix")

            new_track_id = uuid.uuid4().hex[:12]
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            raw_parent_title = str(parent.get("base_title") or parent.get("title") or "Track").strip()
            parent_title = re.sub(r"\s*\(Stem Mix\)$", "", raw_parent_title).strip() or "Track"
            mix_title = f"{parent_title} (Stem Mix)"
            out_path = self.manager.paths.tracks_dir / f"{ts}_{_slugify(parent_title)}_stemmix_{new_track_id[:6]}.{fmt}"
            out_path.parent.mkdir(parents=True, exist_ok=True)

            dur_sec: float | None = None
            new_session_id = parent.get("session_id")
            if stem_files:
                mixed_via_ffmpeg = False
                try:
                    from .stems import mix_stems_ffmpeg

                    res_path = mix_stems_ffmpeg(stem_files, out_path, audio_format=fmt)
                    out_path = Path(res_path)
                    mixed_via_ffmpeg = True
                except ImportError:
                    mixed_via_ffmpeg = False
                except RuntimeError:
                    if not self.fixture_mode:
                        raise
                    mixed_via_ffmpeg = False
                if not mixed_via_ffmpeg:
                    out_path = out_path.with_suffix(".wav")
                    fmt = "wav"
                    dur_sec = _mix_wav_stems_python(stem_files, out_path)
                elif out_path.suffix.lower() == ".wav":
                    dur_sec, _, _ = _analyze_wav_metrics(out_path)
            elif not self.fixture_mode and parent.get("session_id"):
                saved = self.manager.save_stems_mix(str(parent["session_id"]), mix_spec)
                new_session_id = str(saved.get("session_id") or saved.get("id") or parent["session_id"])
                quoted = urllib.parse.quote(new_session_id, safe="")
                audio_bytes = self.manager._http_bytes(f"/api/sessions/{quoted}/{fmt}", timeout=180.0)
                out_path.write_bytes(audio_bytes)
            else:
                raise AceMusicError(f"No separated stem files found for track {track_id}. Run stems.separate first.")

            if dur_sec is None:
                dur_sec = float(parent.get("duration_seconds") or parent.get("duration") or 0.0) or None

            recipe = parent.get("recipe")
            mix_rec: dict[str, Any] = {
                "id": new_track_id,
                "parent_track_id": parent["id"],
                "session_id": f"fixture-stemmix-{uuid.uuid4().hex[:8]}" if self.fixture_mode else new_session_id,
                "take_index": 0,
                "take_count": 1,
                "take_label": "Stem Mix",
                "take_variant": "stem_mix",
                "take_strategy": "stem_mix",
                "stem_mix": mix_spec,
                "creation_mode": parent.get("creation_mode") or "instrumental",
                "user_direction": parent.get("user_direction") or "",
                "title": mix_title,
                "base_title": mix_title,
                "prompt": parent.get("prompt") or "",
                "lyrics": parent.get("lyrics") or "",
                "instrumental": bool(parent.get("instrumental", True)),
                "genre_key": parent.get("genre_key") or "custom",
                "template_id": parent.get("template_id"),
                "audio_path": str(out_path),
                "filename": out_path.name,
                "format": out_path.suffix.lstrip(".").lower() or fmt,
                "duration": dur_sec,
                "duration_seconds": dur_sec,
                "elapsed_seconds": 0.1,
                "bpm": parent.get("bpm"),
                "keyscale": parent.get("keyscale"),
                "timesignature": parent.get("timesignature") or 4,
                "seed": parent.get("seed"),
                "plan": parent.get("plan") or {},
                "score_abc": parent.get("score_abc"),
                "score_path": None,
                "favorite": False,
                "created_at": datetime.now().isoformat(timespec="seconds"),
            }
            mix_rec["qa"] = self._compute_track_qa(mix_rec, recipe)
            with self._lock:
                self.tracks.insert(0, {**mix_rec, "recipe": recipe} if recipe else mix_rec)
                self._save_tracks()
            return {"track": mix_rec, "state": self.state()}

        if method == "track.renderNesHardware":
            tid = str(params.get("id") or params.get("track_id") or "").strip()
            score_abc = str(params.get("score_abc") or "").strip()
            drum_mode = str(params.get("drum_mode") or "full_5ch_dpcm").strip()
            style_hint = str(params.get("style_hint") or "auto").strip() or "auto"
            audio_format = str(params.get("audio_format") or "mp3").strip().lower().lstrip(".")
            title_override = str(params.get("title") or "").strip()

            if drum_mode not in NES_DRUM_MODES:
                raise AceMusicError(
                    f"Invalid drum_mode {drum_mode!r}; expected one of {', '.join(NES_DRUM_MODES)}."
                )
            if style_hint not in ("auto", "stage1", "boss"):
                raise AceMusicError(
                    f"Invalid style_hint {style_hint!r}; expected one of auto, stage1, boss."
                )
            if audio_format not in SUPPORTED_NES_FORMATS:
                raise AceMusicError(
                    f"Unsupported audio_format {audio_format!r}; expected one of {', '.join(SUPPORTED_NES_FORMATS)}."
                )

            parent: dict[str, Any] | None = None
            parent_recipe: dict[str, Any] | None = None
            if tid:
                with self._lock:
                    found = next((dict(t) for t in self.tracks if t.get("id") == tid), None)
                if found is None and not score_abc:
                    raise AceMusicError(f"Track not found: {tid}")
                if found is not None:
                    parent_recipe = found.get("recipe") if isinstance(found.get("recipe"), dict) else None
                    parent = found

            if not score_abc and parent is not None:
                score_abc = str(parent.get("score_abc") or "").strip()
                if not score_abc and parent.get("score_path"):
                    sp = Path(str(parent["score_path"])).expanduser()
                    if sp.is_file():
                        score_abc = sp.read_text(encoding="utf-8", errors="replace").strip()
                if not score_abc and parent.get("audio_path"):
                    sidecar = Path(str(parent["audio_path"])).expanduser().with_suffix(".meta.json")
                    if sidecar.is_file():
                        try:
                            sc_meta = json.loads(sidecar.read_text(encoding="utf-8"))
                            score_abc = str(sc_meta.get("score_abc") or "").strip()
                        except Exception:
                            pass

            if not score_abc:
                raise AceMusicError("No ABC score available for NES 2A03 hardware rendering.")

            base_title = title_override or (str(parent.get("title") or "").strip() if parent else "") or "NES 2A03 Track"
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            slug = _slugify(base_title)
            out_path = self.manager.paths.tracks_dir / f"{ts}_{slug}_nes2a03_{drum_mode}.{audio_format}"

            t0 = time.monotonic()
            render_info = render_abc_to_nes_2a03(
                score_abc,
                out_path,
                drum_mode=drum_mode,
                style_hint=style_hint,
                audio_format=audio_format,
            )
            elapsed = round(time.monotonic() - t0, 3)

            rendered_bpm = int(round(float(render_info["bpm"])))
            rendered_dur = float(render_info["duration_seconds"])
            rendered_keyscale = _keyscale_from_abc_key(render_info.get("key"))
            if parent and str(parent.get("keyscale") or "").strip():
                parent_ks = str(parent["keyscale"]).strip()
                if parent_ks.split()[0].lower() == rendered_keyscale.split()[0].lower():
                    rendered_keyscale = parent_ks
            meter_raw = (parent.get("timesignature") if parent else None) or 4
            try:
                meter_int = int(str(meter_raw).split("/")[0])
            except (TypeError, ValueError):
                meter_int = 4

            default_nes_prompt = (
                "Authentic dry mono NES 2A03 8-bit chiptune hardware render featuring pulse-wave lead, "
                "square-wave arpeggios, 4-bit triangle-wave bass, and LFSR noise percussion, instrumental."
            )
            parent_prompt = str(parent.get("prompt") or "").strip() if parent else ""
            rec_prompt = default_nes_prompt
            rec_title = title_override or (
                f"{parent['title']} (NES 2A03 · {drum_mode})"
                if parent and parent.get("title")
                else f"NES 2A03 Hardware ({drum_mode})"
            )

            plan_obj = {
                "bpm": rendered_bpm,
                "keyscale": rendered_keyscale,
                "timesignature": f"{meter_int}/4",
                "duration": rendered_dur,
                "language": "zxx",
                "caption": default_nes_prompt,
            }

            record: dict[str, Any] = {
                "id": f"trk-{uuid.uuid4().hex[:10]}",
                "title": rec_title,
                "prompt": rec_prompt,
                "parent_prompt": parent_prompt or None,
                "lyrics": str(parent.get("lyrics") or "") if parent else "",
                "creation_mode": "instrumental",
                "instrumental": True,
                "genre_key": (str(parent.get("genre_key") or "").strip() if parent else "") or "game-retro",
                "template_id": parent.get("template_id") if parent else None,
                "variant_id": parent.get("variant_id") if parent else None,
                "parent_track_id": (parent.get("id") if parent else None) or (tid or None),
                "render_engine": "nes-2a03-hardware",
                "nes_drum_mode": drum_mode,
                "purity_profile": "nes-2a03-pure",
                "audio_path": str(out_path),
                "filename": out_path.name,
                "format": audio_format,
                "duration": rendered_dur,
                "duration_seconds": rendered_dur,
                "elapsed_seconds": elapsed,
                "bpm": rendered_bpm,
                "keyscale": rendered_keyscale,
                "timesignature": meter_int,
                "seed": parent.get("seed") if parent else None,
                "plan": plan_obj,
                "score_abc": score_abc,
                "score_path": None,
                "favorite": False,
                "created_at": datetime.now().isoformat(timespec="seconds"),
            }

            meta_path = out_path.with_suffix(".meta.json")
            meta_payload: dict[str, Any] = {
                **record,
                "render": render_info,
            }
            meta_path.write_text(
                json.dumps(meta_payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )

            qa_res = evaluate_track_record_qa(
                record,
                parent_recipe,
                models_dir=self.manager.paths.models_dir,
            )
            record["qa"] = qa_res
            meta_payload["qa"] = qa_res
            meta_path.write_text(
                json.dumps(meta_payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )

            with self._lock:
                stored = {**record, "recipe": parent_recipe} if parent_recipe else dict(record)
                self.tracks.insert(0, stored)
                self._save_tracks()

            return {"ok": True, "track": record, "render": render_info, "state": self.state()}

        if method == "track.evaluateQa":
            tid = str(params.get("id") or params.get("track_id") or "").strip()
            if not tid:
                raise AceMusicError("id is required for track.evaluateQa")
            with self._lock:
                track_snapshot = next((dict(t) for t in self.tracks if t.get("id") == tid), None)
            if track_snapshot is None:
                raise AceMusicError(f"Track not found: {tid}")
            recipe_payload = track_snapshot.get("recipe")
            qa_result = self._compute_track_qa(track_snapshot, recipe_payload)
            with self._lock:
                updated_track: dict[str, Any] | None = None
                for tr in self.tracks:
                    if tr.get("id") == tid:
                        if qa_result is not None:  # None when the file is not there, for one: the score it has stays.
                            tr["qa"] = qa_result
                        updated_track = {k: v for k, v in tr.items() if k != "recipe"}
                        updated_track["has_recipe"] = bool(tr.get("recipe"))
                        break
                if updated_track is not None:
                    self._save_tracks()
            if updated_track is None:
                raise AceMusicError(f"Track not found: {tid}")
            return {"id": tid, "qa": qa_result, "track": updated_track}

        if method == "track.recipe":
            tid = str(params.get("id") or "")
            with self._lock:
                track = next((t for t in self.tracks if t.get("id") == tid), None)
                if track is None:
                    raise AceMusicError(f"Track not found: {tid}")
                return {"id": tid, "recipe": track.get("recipe")}

        if method == "files.setAsideSeen":
            with self._lock:
                try:
                    self.settings["set_aside_seen"] = [self._mark(path) for path in data_folder.damaged_files(self.home_dir)]
                except OSError as exc:
                    raise AceMusicError(f"Could not read {self.home_dir}: {exc}") from exc
                self._save_settings()
                self.set_aside = []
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
                    tr_id = str(tr.get("id") or "").strip()
                    if tr_id and _SAFE_TRACK_ID_RE.fullmatch(tr_id):
                        try:
                            _delete_stems(_safe_stems_dir(self.manager.paths.outputs_dir, tr_id))
                        except ValueError:
                            pass
                self.tracks = kept
                self._save_tracks()
            if not_deleted and method == "track.delete":
                raise AceMusicError(f"Could not delete the file of {not_deleted[0]}; it may be in use")
            return {**self.state(), "failed": not_deleted}

        if method == "track.export":
            raw_source = str(params.get("source_path") or "").strip()
            raw_dest = str(params.get("dest_path") or "").strip()
            if not raw_source or not raw_dest:
                raise AceMusicError("source_path and dest_path are required for track.export")
            source_path = Path(raw_source).expanduser().resolve()
            dest_path = Path(raw_dest).expanduser().resolve()
            allowed_exts = {".wav", ".mp3", ".mpga", ".flac", ".ogg", ".m4a", ".aac"}
            if source_path.suffix.lower() not in allowed_exts:
                raise AceMusicError(f"Unsupported audio extension for export: {source_path.suffix}")
            if not source_path.is_file():
                raise AceMusicError(f"Source audio not found: {source_path}")
            allowed_roots: list[Path] = [
                self.home_dir.resolve(),
                (Path(__file__).resolve().parents[2] / "examples" / "showcase" / "audio").resolve(),
            ]
            if self.bundled_showcase_dir:
                allowed_roots.append(self.bundled_showcase_dir.resolve())
                allowed_roots.append((self.bundled_showcase_dir.parent / "musician_samples").resolve())
            with self._lock:
                known_paths = {
                    Path(str(t.get("audio_path") or "")).expanduser().resolve()
                    for t in self.tracks
                    if t.get("audio_path")
                }
            if source_path not in known_paths and not any(
                source_path == root or source_path.is_relative_to(root)
                for root in allowed_roots
            ):
                raise AceMusicError(f"Source audio path outside allowed roots: {source_path}")
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            if source_path != dest_path:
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

    use_bundled_tools()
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

    def failure(rid: Any, exc: Exception) -> dict[str, Any]:
        return {"id": rid, "error": str(exc), "key": getattr(exc, "key", None), "values": getattr(exc, "values", {}), "ended": getattr(exc, "ended", False)}

    fixture_mode = os.environ.get("TAPE_DECK_TEST_MODE", "").lower() == "fixture"
    try:
        in_use = data_folder.InUse(args.home)  # Before looking up where the data is.
        home_dir = data_folder.data_folder(args.home)
        worker = StudioWorker(home_dir=home_dir, bundled_showcase_dir=args.showcase, fixture_mode=fixture_mode)
    except HomeMoveError as exc:
        print(f"[tape-deck] {exc}", file=sys.stderr, flush=True)
        emit({"fatal": failure(None, exc)})
        return 1
    worker.base_home, worker.in_use = args.home, in_use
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

    def _kit_call(rid: Any, params: dict[str, Any]) -> None:
        emit({"id": rid, "result": worker.kit_service.call(
            rid, str(params.get("method")), params.get("params") or {}, lambda step: emit({"id": rid, "progress": step}),
        )})

    async_rpc_methods = frozenset({
        "setup.importOfflineBundle",
        "data.move",
        "library.refresh",
        "library.downloadAudio",
        "musician.downloadSample",
        "track.exportMany",
        "track.encodeUpload",
        "track.exportVideo",
        "track.renderNesHardware",
        "track.evaluateQa",
        "engine.upgrade",
        "engine.installAudioEncoder",
        "stems.status",
        "stems.installModel",
        "stems.separate",
        "stems.saveMix",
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
                if method in ("update.prepare", "update.resume"):
                    emit({"id": req_id, "result": worker.prepare_update() if method == "update.prepare" else worker.resume_after_update()})
                    continue
                if method == "kit.cancel":
                    worker.kit_service.cancel(params.get("id"))
                    continue
                if method == "kit.call":
                    if not worker.begin_kit_call(req_id):
                        emit({"id": req_id, "result": {"problem": {"key": "app.failed", "detail": "The data folder is being moved, or Tape Deck is being updated."}}})
                        continue
                    threading.Thread(target=_kit_call, args=(req_id, params), name="rpc-kit", daemon=True).start()
                    continue
                if method in async_rpc_methods:
                    def _dispatch_async(
                        _rid: Any = req_id,
                        _method: Any = method,
                        _params: dict[str, Any] = params,
                    ) -> None:
                        try:
                            progress_fn = (
                                (lambda step: emit({"id": _rid, "progress": step}))
                                if _method == "style.reverse"
                                else None
                            )
                            res = worker.handle(_method, _params, on_progress=progress_fn)
                            emit({"id": _rid, "result": res})
                        except Exception as exc:
                            emit(failure(_rid, exc))

                    threading.Thread(
                        target=_dispatch_async,
                        name=f"rpc-{method}",
                        daemon=True,
                    ).start()
                    continue
                result = worker.handle(method, params)
                emit({"id": req_id, "result": result})
            except Exception as exc:
                emit(failure(req_id, exc))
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
