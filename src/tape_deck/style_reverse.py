"""Reference-audio Style Reverse analyzer (Drag-and-Drop Prioritized Fallback Pipeline).

Architecture:
- Engine 1 (`local-tagger`, Priority #1 & ALWAYS enabled by default, 0 GPU VRAM, <0.5s):
  Pure-Python Layer-1 MIR (onset-flux autocorrelation BPM, Krumhansl-Schmuckler Chroma
  key/mode, segmented energy/breakdown curve, acoustic metrics, Top-3 preset matching)
  paired with `audio_tagger.py` (optional ~20 MB PANNs MobileNetV2 ONNX CPU inference or
  zero-dependency multi-band acoustic instrument classifier).
- Engine 2 (`local-cli`, optional user-enabled):
  Auto-detects installed local AI CLIs (`agy` > `claude` > `codex`). When `agy` is
  present, it listens natively to the reference audio via `read_file` with `AudioOptions`
  while trusting Layer-1 MIR BPM/Key ground truth. On absence or any error, falls through
  cleanly to the next enabled engine in the user's priority order.
- Engine 3 (`openai-compatible`, optional user-enabled):
  Sends a compact (<=25s) base64 audio snippet + local MIR ground-truth BPM/Key anchor
  to any OpenAI-compatible `POST /v1/chat/completions` endpoint supporting `input_audio`
  (local vLLM Qwen2-Audio/Qwen2.5-Omni, Music/Audio Flamingo bridge, DashScope, Gemini,
  OpenRouter, OpenAI). On any error or missing config, falls through cleanly to the next
  enabled engine in the priority order.
"""

from __future__ import annotations

import array
import base64
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import wave
from pathlib import Path
from typing import Any, Callable, Sequence

from .audio_tagger import tag_audio_instruments
from .catalog_v4 import BLUEPRINT_BY_ID
from .catalog_world_folk import MODE_SCALE_INTERVALS
from .client import windows_no_window_kwargs
from .musician import (
    ENSEMBLE_BY_ID,
    MUSICIAN_PALETTES,
    MUSICIAN_PRESETS,
    PRESET_BY_ID,
    VARIATION_MACRO_BY_ID,
    _to_zh_term,
    validate_recipe_integrity,
)

MAX_ANALYSIS_SECONDS: float = 90.0
TARGET_SAMPLE_RATE: int = 22050
MAX_MULTIMODAL_SNIPPET_SECONDS: float = 25.0
MAX_MULTIMODAL_SNIPPET_BYTES: int = 1_500_000
SFX_DURATION_THRESHOLD_SECONDS: float = 10.5

REVERSE_ENGINE_IDS: tuple[str, ...] = ("local-tagger", "local-cli", "openai-compatible")
DEFAULT_REVERSE_PRIORITY: list[str] = ["local-tagger", "local-cli", "openai-compatible"]
DEFAULT_REVERSE_ENABLED: dict[str, bool] = {
    "local-tagger": True,
    "local-cli": False,
    "openai-compatible": False,
}


def normalize_reverse_priority(priority: Sequence[str] | None) -> list[str]:
    """Deduplicate valid engine IDs from REVERSE_ENGINE_IDS and append missing ones in default order."""
    valid = set(REVERSE_ENGINE_IDS)
    seen: set[str] = set()
    out: list[str] = []
    if priority is not None and not isinstance(priority, (str, bytes)):
        for raw in priority:
            eng = str(raw or "").strip().lower()
            if eng in valid and eng not in seen:
                seen.add(eng)
                out.append(eng)
    for default_eng in DEFAULT_REVERSE_PRIORITY:
        if default_eng not in seen:
            seen.add(default_eng)
            out.append(default_eng)
    return out


def normalize_reverse_enabled(enabled: dict[str, Any] | None) -> dict[str, bool]:
    """Ensure all 3 engine keys exist as bools, with 'local-tagger' ALWAYS True as zero-fail fallback."""
    out = dict(DEFAULT_REVERSE_ENABLED)
    if isinstance(enabled, dict):
        for eng in REVERSE_ENGINE_IDS:
            if eng in enabled:
                out[eng] = bool(enabled[eng])
    out["local-tagger"] = True
    return out


def resolve_style_reverse_pipeline(
    priority: Sequence[str] | None,
    enabled: dict[str, Any] | None,
) -> list[str]:
    """Return the ordered list of enabled style-reverse engine IDs (always includes local-tagger)."""
    norm_priority = normalize_reverse_priority(priority)
    norm_enabled = normalize_reverse_enabled(enabled)
    ordered = [eng for eng in norm_priority if norm_enabled.get(eng, False)]
    if "local-tagger" not in ordered:
        ordered.append("local-tagger")
    return ordered

_NOTE_NAMES: tuple[str, ...] = (
    "C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B",
)

# Classic Krumhansl-Kessler tonal hierarchy templates (C major / C minor)
_KK_MAJOR: tuple[float, ...] = (
    6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88,
)
_KK_MINOR: tuple[float, ...] = (
    6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17,
)

_MODE_BY_ID: dict[str, dict[str, Any]] = {
    m["id"]: m for m in MUSICIAN_PALETTES["mode_flavors"]
}
_MIXING_BY_EN: dict[str, dict[str, Any]] = {
    m["en"]: m for m in MUSICIAN_PALETTES["mixing_post"]
}

_VALID_ROLES: tuple[str, ...] = ("lead", "harmony", "bass", "rhythm", "texture")
_PALETTE_ROLE_BY_EN: dict[str, str] = {
    str(item.get("en") or "").strip().lower(): role
    for role in _VALID_ROLES
    for item in (MUSICIAN_PALETTES.get("instruments") or {}).get(role, [])
    if str(item.get("en") or "").strip()
}

_FRESH_TWIST_SOLO_POOL: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("expressive soaring alto saxophone solo", "深情嘹亮中音萨克斯独奏", ("sax", "saxophone")),
    ("expressive melodic electric guitar solo", "深情旋律电吉他独奏", ("electric guitar", "guitar")),
    ("lyrical solo acoustic grand piano", "抒情原声三角钢琴独奏", ("piano", "dx7", "rhodes")),
    ("soaring analog synth lead solo", "模拟合成器主奏独奏", ("synth", "square-wave", "pulse")),
    ("expressive solo concert violin", "抒情独奏小提琴", ("violin", "erhu", "strings")),
    ("muted jazz trumpet solo", "弱音爵士小号独奏", ("trumpet", "brass", "horn")),
    ("airy bamboo dizi flute solo", "清亮竹笛独奏", ("flute", "dizi", "xiao", "shakuhachi")),
)

_FFT_PLAN_CACHE: dict[int, tuple[list[int], list[float], list[tuple[int, int, list[float], list[float]]]]] = {}


def _get_fft_plan(n: int) -> tuple[list[int], list[float], list[tuple[int, int, list[float], list[float]]]]:
    """Return cached (bit_reverse_idx, hann_window, stage_twiddles) for power-of-2 radix-2 FFT."""
    cached = _FFT_PLAN_CACHE.get(n)
    if cached is not None:
        return cached
    bits = n.bit_length() - 1
    bit_rev = [0] * n
    for i in range(n):
        rev = 0
        x = i
        for _ in range(bits):
            rev = (rev << 1) | (x & 1)
            x >>= 1
        bit_rev[i] = rev

    two_pi_over_nm1 = 2.0 * math.pi / max(1, n - 1)
    hann = [0.5 * (1.0 - math.cos(two_pi_over_nm1 * i)) for i in range(n)]

    stages: list[tuple[int, int, list[float], list[float]]] = []
    size = 2
    while size <= n:
        half = size // 2
        angle_step = -2.0 * math.pi / size
        wr = [math.cos(angle_step * k) for k in range(half)]
        wi = [math.sin(angle_step * k) for k in range(half)]
        stages.append((size, half, wr, wi))
        size <<= 1

    plan = (bit_rev, hann, stages)
    _FFT_PLAN_CACHE[n] = plan
    return plan


def _rfft_mag_pow(samples: list[float], n: int) -> tuple[list[float], list[float]]:
    """Compute one-sided magnitude & power spectra (bins 0..n//2) via iterative radix-2 FFT."""
    bit_rev, hann, stages = _get_fft_plan(n)
    re_buf = [0.0] * n
    im_buf = [0.0] * n
    for i in range(n):
        re_buf[bit_rev[i]] = samples[i] * hann[i]

    for size, half, wr_tab, wi_tab in stages:
        for start in range(0, n, size):
            mid = start + half
            for k in range(half):
                idx1 = start + k
                idx2 = mid + k
                wr = wr_tab[k]
                wi = wi_tab[k]
                r2 = re_buf[idx2]
                i2 = im_buf[idx2]
                tr = wr * r2 - wi * i2
                ti = wr * i2 + wi * r2
                r1 = re_buf[idx1]
                i1 = im_buf[idx1]
                re_buf[idx1] = r1 + tr
                im_buf[idx1] = i1 + ti
                re_buf[idx2] = r1 - tr
                im_buf[idx2] = i1 - ti

    half_n = n // 2 + 1
    mags = [0.0] * half_n
    pows = [0.0] * half_n
    for k in range(half_n):
        p = re_buf[k] * re_buf[k] + im_buf[k] * im_buf[k]
        pows[k] = p
        mags[k] = math.sqrt(p)
    return mags, pows


def _probe_duration_seconds(audio_path: Path) -> float | None:
    """Return full audio duration via stdlib wave (for WAV) or ffprobe."""
    if audio_path.suffix.lower() == ".wav":
        try:
            with wave.open(str(audio_path), "rb") as wf:
                fr = wf.getframerate()
                if fr > 0:
                    return wf.getnframes() / float(fr)
        except Exception:
            pass

    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        try:
            proc = subprocess.run(
                [
                    ffprobe,
                    "-v", "error",
                    "-show_entries", "format=duration",
                    "-of", "default=noprint_wrappers=1:nokey=1",
                    str(audio_path),
                ],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
                **windows_no_window_kwargs(force=True),
            )
            if proc.returncode == 0 and proc.stdout.strip():
                val = float(proc.stdout.strip().splitlines()[0])
                if math.isfinite(val) and val > 0:
                    return val
        except Exception:
            pass
    return None


def _decode_wav_stdlib(audio_path: Path, max_seconds: float) -> tuple[int, array.array, float]:
    """Decode PCM WAV via Python stdlib `wave` into interleaved stereo float32 `array('f')`."""
    with wave.open(str(audio_path), "rb") as wf:
        sr = wf.getframerate()
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        total_frames = wf.getnframes()
        if sr <= 0 or ch <= 0 or total_frames <= 0:
            raise ValueError(f"Empty or invalid WAV file: {audio_path}")
        full_duration = total_frames / float(sr)
        max_frames = min(total_frames, int(round(sr * max_seconds)))
        raw = wf.readframes(max_frames)

    frame_bytes = ch * sw
    actual_frames = len(raw) // frame_bytes
    if actual_frames <= 0:
        raise ValueError(f"WAV contains no readable frames: {audio_path}")

    stereo = array.array("f")
    if sw == 2:
        pcm = array.array("h")
        pcm.frombytes(raw[: actual_frames * frame_bytes])
        if sys.byteorder != "little":
            pcm.byteswap()
        inv = 1.0 / 32768.0
        if ch == 2:
            stereo.extend(v * inv for v in pcm)
        elif ch == 1:
            for v in pcm:
                fv = v * inv
                stereo.append(fv)
                stereo.append(fv)
        else:
            for i in range(actual_frames):
                base = i * ch
                stereo.append(pcm[base] * inv)
                stereo.append(pcm[base + 1] * inv)
    elif sw == 1:
        inv = 1.0 / 128.0
        for i in range(actual_frames):
            base = i * ch
            l_val = (raw[base] - 128) * inv
            r_val = (raw[base + 1] - 128) * inv if ch > 1 else l_val
            stereo.append(l_val)
            stereo.append(r_val)
    elif sw == 3:
        inv = 1.0 / 8388608.0
        for i in range(actual_frames):
            base = i * frame_bytes
            b0 = raw[base : base + 3]
            l_int = int.from_bytes(b0, "little", signed=True)
            if ch > 1:
                b1 = raw[base + 3 : base + 6]
                r_int = int.from_bytes(b1, "little", signed=True)
            else:
                r_int = l_int
            stereo.append(l_int * inv)
            stereo.append(r_int * inv)
    elif sw == 4:
        pcm32 = array.array("i")
        pcm32.frombytes(raw[: actual_frames * frame_bytes])
        if sys.byteorder != "little":
            pcm32.byteswap()
        inv = 1.0 / 2147483648.0
        if ch == 2:
            stereo.extend(v * inv for v in pcm32)
        elif ch == 1:
            for v in pcm32:
                fv = v * inv
                stereo.append(fv)
                stereo.append(fv)
        else:
            for i in range(actual_frames):
                base = i * ch
                stereo.append(pcm32[base] * inv)
                stereo.append(pcm32[base + 1] * inv)
    else:
        raise ValueError(f"Unsupported WAV sample width: {sw} bytes")

    # 2x boxcar decimation for high-rate WAVs (>=40 kHz) to match ~22.05 kHz analysis grid
    if sr >= 40000 and actual_frames >= 4:
        half_frames = actual_frames // 2
        dec = array.array("f", [0.0] * (half_frames * 2))
        for i in range(half_frames):
            s0 = i * 4
            dec[i * 2] = 0.5 * (stereo[s0] + stereo[s0 + 2])
            dec[i * 2 + 1] = 0.5 * (stereo[s0 + 1] + stereo[s0 + 3])
        stereo = dec
        sr = sr // 2

    return sr, stereo, full_duration


def _decode_audio_stereo_f32(
    audio_path: Path,
    max_seconds: float = MAX_ANALYSIS_SECONDS,
) -> tuple[int, array.array, float]:
    """Decode audio (max first `max_seconds`) to stereo float32 PCM via ffmpeg or stdlib wave."""
    if not audio_path.is_file() or audio_path.stat().st_size < 44:
        raise FileNotFoundError(f"Audio file missing or empty: {audio_path}")

    full_duration = _probe_duration_seconds(audio_path)

    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        try:
            proc = subprocess.run(
                [
                    ffmpeg,
                    "-v", "error",
                    "-i", str(audio_path),
                    "-t", f"{max_seconds:.2f}",
                    "-f", "f32le",
                    "-acodec", "pcm_f32le",
                    "-ac", "2",
                    "-ar", str(TARGET_SAMPLE_RATE),
                    "pipe:1",
                ],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=30,
                **windows_no_window_kwargs(force=True),
            )
            if proc.returncode == 0 and len(proc.stdout) >= 16:
                n_bytes = len(proc.stdout) - (len(proc.stdout) % 8)
                arr = array.array("f")
                arr.frombytes(proc.stdout[:n_bytes])
                if sys.byteorder != "little":
                    arr.byteswap()
                decoded_dur = (len(arr) // 2) / float(TARGET_SAMPLE_RATE)
                return TARGET_SAMPLE_RATE, arr, (full_duration if full_duration is not None else decoded_dur)
        except Exception:
            pass

    if audio_path.suffix.lower() == ".wav":
        return _decode_wav_stdlib(audio_path, max_seconds)

    raise RuntimeError(
        f"Failed to decode '{audio_path.name}'. Decoding it needs ffmpeg, which the desktop app contains; a checkout uses the one on PATH."
    )


def _pearson_corr(xs: list[float], ys: tuple[float, ...]) -> float:
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    num = 0.0
    dx2 = 0.0
    dy2 = 0.0
    for i in range(n):
        dx = xs[i] - mx
        dy = ys[i] - my
        num += dx * dy
        dx2 += dx * dx
        dy2 += dy * dy
    denom = math.sqrt(dx2 * dy2)
    return (num / denom) if denom > 1e-12 else 0.0


def _estimate_key_and_mode(chroma: list[float]) -> tuple[str, str, str, str, float]:
    """Run Krumhansl-Schmuckler 24-key correlation and modal degree disambiguation."""
    if len(chroma) != 12 or sum(chroma) <= 1e-12:
        return "C", "major", "C major", "ionian", 0.0

    scores: list[tuple[float, int, str]] = []
    for root in range(12):
        rotated = [chroma[(root + i) % 12] for i in range(12)]
        r_maj = _pearson_corr(rotated, _KK_MAJOR)
        r_min = _pearson_corr(rotated, _KK_MINOR)
        scores.append((r_maj, root, "major"))
        scores.append((r_min, root, "minor"))

    scores.sort(key=lambda item: item[0], reverse=True)
    best_r, best_root, best_scale = scores[0]
    second_r = scores[1][0] if len(scores) > 1 else 0.0
    margin = max(0.0, best_r - second_r)

    # Confidence combines raw template correlation with margin over runner-up
    conf_raw = 0.65 * max(0.0, best_r) + 0.35 * min(1.0, margin * 3.5)
    key_conf = round(max(0.0, min(1.0, conf_raw)), 3)

    key_root = _NOTE_NAMES[best_root]
    key_label = f"{key_root} {best_scale}"

    # Characteristic modal degree comparison within detected major/minor family.
    # Require the modal degree to both exceed uniform chroma average and clearly dominate
    # its diatonic counterpart so plain major/minor tracks are not spuriously re-tagged.
    if best_scale == "major":
        p4 = chroma[(best_root + 5) % 12]
        sharp4 = chroma[(best_root + 6) % 12]
        b7 = chroma[(best_root + 10) % 12]
        maj7 = chroma[(best_root + 11) % 12]
        if sharp4 >= 0.095 and sharp4 > p4 * 1.55 and (sharp4 - p4) >= 0.025:
            suggested_mode = "lydian"
        elif b7 >= 0.095 and b7 > maj7 * 1.55 and (b7 - maj7) >= 0.025:
            suggested_mode = "mixolydian"
        else:
            suggested_mode = "ionian"
    else:
        b2 = chroma[(best_root + 1) % 12]
        nat2 = chroma[(best_root + 2) % 12]
        b6 = chroma[(best_root + 8) % 12]
        nat6 = chroma[(best_root + 9) % 12]
        if b2 >= 0.095 and b2 > nat2 * 1.55 and (b2 - nat2) >= 0.025:
            suggested_mode = "phrygian"
        elif nat6 >= 0.095 and nat6 > b6 * 1.55 and (nat6 - b6) >= 0.025:
            suggested_mode = "dorian"
        else:
            suggested_mode = "aeolian"

    return key_root, best_scale, key_label, suggested_mode, key_conf


def _smooth_envelope(values: list[float]) -> list[float]:
    """Apply a 50ms symmetric low-pass smoothing kernel (10ms hop) to suppress audio-rate chord beating."""
    n = len(values)
    if n < 5:
        return list(values)
    # 5-tap Hann-like kernel on 10ms frames (~50ms effective window)
    w0, w1, w2 = 0.12, 0.23, 0.30
    out = [0.0] * n
    out[0] = values[0]
    out[1] = 0.25 * values[0] + 0.50 * values[1] + 0.25 * values[2]
    for i in range(2, n - 2):
        out[i] = (
            w0 * (values[i - 2] + values[i + 2])
            + w1 * (values[i - 1] + values[i + 1])
            + w2 * values[i]
        )
    out[n - 2] = 0.25 * values[n - 3] + 0.50 * values[n - 2] + 0.25 * values[n - 1]
    out[n - 1] = values[n - 1]
    return out


def _estimate_bpm_and_onsets(
    frame_rms: list[float],
    frame_hf: list[float],
    fps: float,
    analyzed_seconds: float,
) -> tuple[int, float, float]:
    """Compute onset strength envelope, onset density (Hz), and octave-disambiguated BPM."""
    n = len(frame_rms)
    if n < 12:
        return 100, 0.0, 0.0

    # Smooth 10ms energy envelopes across ~50ms to prevent low-frequency interval beating
    # (e.g., 30-70 Hz chord interference) from polluting rhythmic onset flux.
    sm_rms = _smooth_envelope(frame_rms)
    sm_hf = _smooth_envelope(frame_hf)

    # Half-wave rectified energy flux + high-frequency difference flux
    e_flux = [0.0] * n
    hf_flux = [0.0] * n
    e_sq = 0.0
    hf_sq = 0.0
    for i in range(1, n):
        de = sm_rms[i] - sm_rms[i - 1]
        if de > 0.0:
            e_flux[i] = de
            e_sq += de * de
        dh = sm_hf[i] - sm_hf[i - 1]
        if dh > 0.0:
            hf_flux[i] = dh
            hf_sq += dh * dh

    e_scale = math.sqrt(e_sq / n) if e_sq > 1e-18 else 1.0
    hf_scale = math.sqrt(hf_sq / n) if hf_sq > 1e-18 else 1.0

    raw_onset = [0.65 * (e_flux[i] / e_scale) + 0.35 * (hf_flux[i] / hf_scale) for i in range(n)]

    # Subtract local moving average (radius ~120ms) for adaptive onset strength
    rad = max(3, int(round(fps * 0.12)))
    prefix = [0.0] * (n + 1)
    acc = 0.0
    for i in range(n):
        acc += raw_onset[i]
        prefix[i + 1] = acc

    onset = [0.0] * n
    for i in range(n):
        lo = max(0, i - rad)
        hi = min(n, i + rad + 1)
        local_mean = (prefix[hi] - prefix[lo]) / float(hi - lo)
        val = raw_onset[i] - local_mean
        if val > 0.0:
            onset[i] = val

    # Onset peak picking for onset_density_hz using signal-RMS-relative flux with an
    # absolute relative-jump gate so smooth drumless ambient/pad tracks stay < 1.2 Hz.
    global_rms = math.sqrt(sum(r * r for r in sm_rms) / float(n))
    rel_flux = [0.0] * n
    if global_rms > 1e-6:
        rms_floor = 0.15 * global_rms
        for i in range(1, n):
            de = sm_rms[i] - sm_rms[i - 1]
            if de > 0.0 and sm_rms[i] >= rms_floor:
                rel_flux[i] = de / max(sm_rms[i - 1], rms_floor)

    rel_thresh = 0.08
    min_gap = max(2, int(round(fps * 0.10)))  # 100ms refractory gap
    onsets_count = 0
    last_peak = -min_gap
    for i in range(1, n - 1):
        v = rel_flux[i]
        if v >= rel_thresh and v >= rel_flux[i - 1] and v >= rel_flux[i + 1]:
            if i - last_peak >= min_gap:
                onsets_count += 1
                last_peak = i
    onset_density_hz = onsets_count / max(0.5, analyzed_seconds)

    # Autocorrelation over up to first 45s (keeps pure-Python runtime fast and accurate)
    ac_n = min(n, int(round(fps * 45.0)))
    seq = onset[:ac_n]
    if sum(seq) <= 1e-9 or ac_n < int(round(fps * 1.5)):
        return 100, 0.0, round(onset_density_hz, 2)

    lag_min = max(4, int(math.floor(fps * 60.0 / 185.0)))
    lag_max = min(ac_n // 2, int(math.ceil(fps * 60.0 / 60.0)))
    if lag_max <= lag_min + 2:
        return 100, 0.0, round(onset_density_hz, 2)

    # Also compute half-lags and double-lags for octave disambiguation
    eval_lo = max(3, lag_min // 2)
    eval_hi = min(ac_n - 2, min(lag_max * 2 + 2, int(ac_n * 0.75)))

    # Precompute prefix energy for normalized autocorrelation
    sq_pref = [0.0] * (ac_n + 1)
    s_acc = 0.0
    for i in range(ac_n):
        s_acc += seq[i] * seq[i]
        sq_pref[i + 1] = s_acc

    corr: dict[int, float] = {}
    for lag in range(eval_lo, eval_hi + 1):
        span = ac_n - lag
        if span < 8:
            corr[lag] = 0.0
            continue
        dot = 0.0
        for i in range(span):
            dot += seq[i] * seq[i + lag]
        e1 = sq_pref[span]
        e2 = sq_pref[ac_n] - sq_pref[lag]
        denom = math.sqrt(e1 * e2)
        corr[lag] = (dot / denom) if denom > 1e-12 else 0.0

    # Score candidate lags in [lag_min, lag_max] with onset-density-aware musical tempo
    # prior + octave & 3/2 hemiola/gallop sub-harmonic disambiguation.
    # Low-onset tracks keep a ~96-100 BPM prior (protecting slow 65-85 BPM tracks from
    # 2x doubling); dense percussive tracks (>= 4.0 Hz onsets, e.g., 150+ BPM 8-bit boss
    # or anime rock) smoothly shift the prior upward so they do not fold to 1/2 or 2/3 BPM.
    if onset_density_hz <= 2.2:
        prior_center = 96.0
    elif onset_density_hz < 4.0:
        t_od = (onset_density_hz - 2.2) / 1.8
        prior_center = 96.0 + t_od * 26.0
    else:
        t_od = min(1.0, (onset_density_hz - 4.0) / 1.5)
        prior_center = 122.0 + t_od * 26.0  # up to 148 BPM for >= 5.5 Hz fast tracks

    best_lag = lag_min
    best_score = -1.0
    cand_corrs: list[float] = []
    for lag in range(lag_min, lag_max + 1):
        r = corr.get(lag, 0.0)
        cand_corrs.append(r)
        bpm_cand = 60.0 * fps / float(lag)

        # Gentle log-normal prior with wide sigma (~0.95) centered on onset-density regime
        prior = math.exp(-0.5 * ((math.log2(bpm_cand / prior_center)) / 0.95) ** 2)

        # Mild harmonic confirmation at double period (2*lag = half tempo) without
        # letting a 2x subdivision steal a slow beat's primary autocorrelation peak.
        dbl = lag * 2
        r_dbl = corr.get(dbl, 0.0) if dbl in corr else 0.0
        harm = r + 0.08 * r_dbl

        # 1. Octave/double-period alias penalty:
        #    - Standard tracks: only penalize when 2x subdivision is nearly as strong (>= 0.90*r)
        #      and slower lag is not clearly stronger (r > 1.06 * r_half).
        #    - High-onset fast tracks (>= 3.8 Hz): if bpm_cand < 100 and its 2x tempo (<= 180 BPM)
        #      also shows strong periodicity (>= 0.72*r), penalize the half-tempo fold.
        half = lag // 2
        alias_factor = 1.0
        if half >= lag_min and (bpm_cand * 2.0) <= 180.0:
            r_half = max(corr.get(half, 0.0), corr.get(half + 1, 0.0))
            if onset_density_hz >= 3.8 and bpm_cand < 100.0 and r > 0.05 and r_half >= 0.72 * r:
                alias_factor = 0.58
            elif (bpm_cand * 2.0) <= 175.0 and r > 0.05 and r_half >= 0.90 * r and not (r > 1.06 * r_half):
                alias_factor = 0.68

        # 2. 3/2 sub-harmonic (dotted-quarter / gallop) alias penalty on dense fast tracks:
        #    e.g., 152 BPM syncopated gallop can show a strong 3-sixteenth/dotted-quarter lag at
        #    101 BPM (= 152 * 2/3). If the 1.5x tempo lag (lag * 2/3) AND its 2-beat period
        #    (2 * lag_23) are both strong, penalize the 2/3 sub-harmonic alias.
        if onset_density_hz >= 4.0 and bpm_cand < 120.0 and (bpm_cand * 1.5) <= 185.0:
            lag_23 = int(round(lag * (2.0 / 3.0)))
            if lag_23 >= lag_min:
                r_23 = max(
                    corr.get(lag_23 - 1, 0.0),
                    corr.get(lag_23, 0.0),
                    corr.get(lag_23 + 1, 0.0),
                )
                lag_43 = lag_23 * 2
                r_43 = max(
                    corr.get(lag_43 - 1, 0.0),
                    corr.get(lag_43, 0.0),
                    corr.get(lag_43 + 1, 0.0),
                )
                if r > 0.05 and r_23 >= 0.75 * r and r_43 >= 0.75 * r_23:
                    alias_factor *= 0.68

        score = harm * prior * alias_factor
        if score > best_score:
            best_score = score
            best_lag = lag

    # Parabolic sub-frame refinement around best_lag using raw autocorrelation R
    r_prev = corr.get(best_lag - 1, 0.0)
    r_curr = corr.get(best_lag, 0.0)
    r_next = corr.get(best_lag + 1, 0.0)
    refined_lag = float(best_lag)
    denom = r_prev - 2.0 * r_curr + r_next
    if r_curr >= r_prev and r_curr >= r_next and abs(denom) > 1e-9:
        delta = 0.5 * (r_prev - r_next) / denom
        if -0.5 <= delta <= 0.5:
            refined_lag = best_lag + delta

    bpm_est = int(round(60.0 * fps / max(1.0, refined_lag)))
    bpm_est = max(60, min(185, bpm_est))

    sorted_c = sorted(cand_corrs)
    med_r = sorted_c[len(sorted_c) // 2] if sorted_c else 0.0
    bpm_conf = max(0.0, min(1.0, (r_curr - med_r) / max(0.15, 1.0 - med_r)))

    return bpm_est, round(bpm_conf, 3), round(onset_density_hz, 2)


def _analyze_temporal_segments(
    left: Sequence[float],
    right: Sequence[float],
    sr: int,
    bpm: float | int | None,
    duration: float,
) -> dict[str, Any]:
    """Slice stereo PCM into beat-aligned 4–8 bar windows (or 8s fallback) targeting 12–16 points.

    Computes per-window RMS dB, onset density, and HF brightness proxy to extract:
    - energy_curve: 12–16 normalized floats in [0.0, 1.0] (3 decimals)
    - segment_profile: has_breakdown, breakdown_position (0..1), dynamic_contrast_db, arc_shape
    """
    n_frames = min(len(left), len(right))
    if n_frames < 32 or sr <= 0:
        return {
            "energy_curve": [0.0] * 12,
            "segment_profile": {
                "has_breakdown": False,
                "breakdown_position": 0.0,
                "dynamic_contrast_db": 0.0,
                "arc_shape": "steady",
            },
        }

    actual_dur = n_frames / float(sr)
    if duration > 0 and actual_dur <= 0:
        actual_dur = float(duration)

    # Beat-aligned 4–8 bar windowing (scaling to 2/1/0.5 bars on shorter clips) or 8s fallback
    win_sec: float | None = None
    if bpm is not None:
        try:
            bpm_f = float(bpm)
        except (TypeError, ValueError):
            bpm_f = 0.0
        if 40.0 <= bpm_f <= 240.0:
            bar_sec = 240.0 / bpm_f  # 4 beats per bar
            for bars in (8.0, 4.0, 2.0, 1.0, 0.5):
                cand = bars * bar_sec
                if cand > 0 and (actual_dur / cand) >= 10.5:
                    win_sec = cand
                    break

    if win_sec is None:
        win_sec = 8.0 if actual_dur >= 80.0 else max(0.1, actual_dur / 14.0)

    n_pts = max(12, min(16, int(round(actual_dur / max(win_sec, 1e-3)))))
    stride = 1 if n_frames <= sr * 25 else 2

    win_rms: list[float] = []
    win_dbs: list[float] = []
    win_onsets: list[float] = []
    win_bright: list[float] = []

    sub_len = max(32, int(round(sr * 0.02)))  # 20ms sub-frames for local onset density

    for idx in range(n_pts):
        s0 = int(round(idx * n_frames / float(n_pts)))
        s1 = int(round((idx + 1) * n_frames / float(n_pts)))
        if s1 <= s0:
            s1 = min(n_frames, s0 + 1)
        seg_frames = s1 - s0
        seg_dur = max(1e-3, seg_frames / float(sr))

        sq_sum = 0.0
        mono_sq = 0.0
        hf_sq = 0.0
        cnt = 0
        prev_m = 0.5 * (left[s0] + right[s0])

        # Also accumulate 20ms sub-frame RMS inside window for per-window onset density
        n_sub = max(1, seg_frames // sub_len)
        sub_rms_list: list[float] = []
        sub_acc = 0.0
        sub_cnt = 0
        next_sub_boundary = s0 + sub_len

        i = s0
        while i < s1:
            lv = left[i]
            rv = right[i]
            mv = 0.5 * (lv + rv)
            e = 0.5 * (lv * lv + rv * rv)
            sq_sum += e
            mono_sq += mv * mv

            if stride == 1:
                dm = mv - prev_m
                hf_sq += dm * dm
                prev_m = mv
            elif i + 1 < s1:
                mv_next = 0.5 * (left[i + 1] + right[i + 1])
                dm = mv_next - mv
                hf_sq += dm * dm

            sub_acc += mv * mv
            sub_cnt += 1
            cnt += 1
            i += stride

            if i >= next_sub_boundary or i >= s1:
                if sub_cnt > 0:
                    sub_rms_list.append(math.sqrt(sub_acc / sub_cnt))
                sub_acc = 0.0
                sub_cnt = 0
                next_sub_boundary += sub_len

        w_rms = math.sqrt(sq_sum / max(1, cnt))
        w_db = 20.0 * math.log10(max(w_rms, 1e-6))
        m_rms = math.sqrt(mono_sq / max(1, cnt))
        hf_rms = math.sqrt(hf_sq / max(1, cnt))
        bright = min(1.0, (hf_rms / max(m_rms, 1e-6)) / 1.4142)

        # Count relative RMS onset peaks inside this window
        onset_peaks = 0
        if len(sub_rms_list) >= 3 and w_rms > 1e-5:
            floor = 0.15 * w_rms
            min_gap = max(1, int(round(0.10 / max(0.02, seg_dur / max(1, len(sub_rms_list))))))
            last_pk = -min_gap
            for k in range(1, len(sub_rms_list)):
                prev_r = sub_rms_list[k - 1]
                cur_r = sub_rms_list[k]
                if cur_r >= floor and cur_r > prev_r:
                    rel = (cur_r - prev_r) / max(prev_r, floor)
                    if rel >= 0.14 and (k - last_pk) >= min_gap:
                        onset_peaks += 1
                        last_pk = k
        onset_hz = onset_peaks / seg_dur

        win_rms.append(w_rms)
        win_dbs.append(w_db)
        win_onsets.append(onset_hz)
        win_bright.append(bright)

    max_rms = max(win_rms) if win_rms else 0.0
    if max_rms > 1e-6:
        energy_curve = [round(max(0.0, min(1.0, r / max_rms)), 3) for r in win_rms]
    else:
        energy_curve = [0.0] * n_pts

    active_dbs = [d for d in win_dbs if d > -65.0]
    if not active_dbs:
        active_dbs = win_dbs
    dynamic_contrast_db = round(max(0.0, max(active_dbs) - min(active_dbs)), 2)

    # Interior breakdown detection (must dip below BOTH pre-breakdown peak and post-breakdown return)
    lo_idx = max(2, int(math.floor(n_pts * 0.20)))
    hi_idx = min(n_pts - 2, int(math.ceil(n_pts * 0.85)))
    avg_onset = sum(win_onsets) / float(n_pts)
    avg_bright = sum(win_bright) / float(n_pts)

    best_bd_idx = -1
    best_drop_db = 0.0
    for idx in range(lo_idx, hi_idx):
        pre_peak = max(win_dbs[:idx])
        post_peak = max(win_dbs[idx + 1 :])
        shoulder_db = min(pre_peak, post_peak)
        drop_db = shoulder_db - win_dbs[idx]
        onset_dip = avg_onset > 0.4 and win_onsets[idx] < avg_onset * 0.65
        bright_dip = avg_bright > 0.05 and win_bright[idx] < avg_bright * 0.72
        if drop_db >= 4.5 or (drop_db >= 3.2 and (onset_dip or bright_dip)):
            if drop_db > best_drop_db:
                best_drop_db = drop_db
                best_bd_idx = idx

    has_breakdown = best_bd_idx >= 0
    breakdown_position = round((best_bd_idx + 0.5) / float(n_pts), 3) if has_breakdown else 0.0

    # Classify overall temporal arc_shape
    max_step_db = max(
        (abs(win_dbs[i] - win_dbs[i - 1]) for i in range(1, n_pts)),
        default=0.0,
    )
    third = max(1, n_pts // 3)
    early_db = sum(win_dbs[:third]) / float(third)
    late_db = sum(win_dbs[-third:]) / float(third)

    # Pearson correlation of window dB with monotonic time index
    t_vals = [float(i) for i in range(n_pts)]
    mt = sum(t_vals) / float(n_pts)
    md = sum(win_dbs) / float(n_pts)
    num = sum((t_vals[i] - mt) * (win_dbs[i] - md) for i in range(n_pts))
    den_t = math.sqrt(sum((t_vals[i] - mt) ** 2 for i in range(n_pts)))
    den_d = math.sqrt(sum((win_dbs[i] - md) ** 2 for i in range(n_pts)))
    trend_r = (num / (den_t * den_d)) if (den_t > 1e-9 and den_d > 1e-9) else 0.0

    if dynamic_contrast_db < 3.5 and not has_breakdown:
        arc_shape = "steady"
    elif has_breakdown:
        arc_shape = "verse-chorus-bridge"
    elif (late_db - early_db) >= 3.5 and trend_r >= 0.45:
        arc_shape = "explosive" if (dynamic_contrast_db >= 14.0 and max_step_db >= 10.0) else "gradual-build"
    elif dynamic_contrast_db >= 9.0 and max_step_db >= 6.5:
        arc_shape = "explosive"
    elif dynamic_contrast_db >= 5.0:
        arc_shape = "verse-chorus-bridge"
    else:
        arc_shape = "steady"

    return {
        "energy_curve": energy_curve,
        "segment_profile": {
            "has_breakdown": has_breakdown,
            "breakdown_position": breakdown_position,
            "dynamic_contrast_db": dynamic_contrast_db,
            "arc_shape": arc_shape,
        },
    }


def _compute_mir_features(
    sr: int,
    stereo: array.array,
    full_duration: float,
) -> dict[str, Any]:
    """Compute all Layer 1 MIR acoustic features in pure Python stdlib."""
    n_frames = len(stereo) // 2
    if n_frames < 64:
        raise ValueError("Audio too short for acoustic analysis.")
    analyzed_seconds = n_frames / float(sr)

    # ---- Pass 1: 10ms frame RMS, HF flux, stereo width, global RMS/peak/crest ----
    frame_len = max(64, int(round(sr * 0.01)))
    fps = sr / float(frame_len)
    n_env_frames = n_frames // frame_len
    if n_env_frames < 1:
        frame_len = n_frames
        fps = sr / float(frame_len)
        n_env_frames = 1

    # Stride pairs for long tracks (>25s) to stay well under 0.35s in pure Python
    step = 1 if analyzed_seconds <= 25.0 else 2

    frame_rms = [0.0] * n_env_frames
    frame_hf = [0.0] * n_env_frames

    sum_l = 0.0
    sum_r = 0.0
    sum_ll = 0.0
    sum_rr = 0.0
    sum_lr = 0.0
    sum_sq = 0.0
    peak = 0.0
    global_cnt = 0

    for f_idx in range(n_env_frames):
        base_frame = f_idx * frame_len
        end_frame = base_frame + frame_len
        f_sq = 0.0
        f_hf_sq = 0.0
        f_cnt = 0
        prev_m = 0.5 * (stereo[base_frame * 2] + stereo[base_frame * 2 + 1])

        i = base_frame
        while i < end_frame:
            idx = i * 2
            lv = stereo[idx]
            rv = stereo[idx + 1]
            mv = 0.5 * (lv + rv)

            alv = abs(lv)
            arv = abs(rv)
            if alv > peak:
                peak = alv
            if arv > peak:
                peak = arv

            sum_l += lv
            sum_r += rv
            sum_ll += lv * lv
            sum_rr += rv * rv
            sum_lr += lv * rv
            sum_sq += 0.5 * (lv * lv + rv * rv)
            f_sq += mv * mv

            if step == 1:
                dm = mv - prev_m
                f_hf_sq += dm * dm
                prev_m = mv
            elif i + 1 < end_frame:
                idx_n = (i + 1) * 2
                mv_next = 0.5 * (stereo[idx_n] + stereo[idx_n + 1])
                dm = mv_next - mv
                f_hf_sq += dm * dm

            f_cnt += 1
            global_cnt += 1
            i += step

        if f_cnt > 0:
            frame_rms[f_idx] = math.sqrt(f_sq / f_cnt)
            frame_hf[f_idx] = math.sqrt(f_hf_sq / f_cnt)

    rms = math.sqrt(sum_sq / max(1, global_cnt))
    rms_dbfs = 20.0 * math.log10(max(rms, 1e-6))
    peak_dbfs = 20.0 * math.log10(max(peak, 1e-6))
    crest_factor_db = peak_dbfs - rms_dbfs

    inv_g = 1.0 / max(1, global_cnt)
    ml = sum_l * inv_g
    mr = sum_r * inv_g
    vl = max(0.0, sum_ll * inv_g - ml * ml)
    vr = max(0.0, sum_rr * inv_g - mr * mr)
    if vl > 1e-10 and vr > 1e-10:
        cov = sum_lr * inv_g - ml * mr
        corr = max(-1.0, min(1.0, cov / math.sqrt(vl * vr)))
        stereo_width = max(0.0, min(1.0, 1.0 - abs(corr)))
    else:
        stereo_width = 0.0

    # Dynamic swell (climax 50%-85% vs intro 5%-30%)
    if n_env_frames >= 10:
        i0 = int(0.05 * n_env_frames)
        i1 = max(i0 + 1, int(0.30 * n_env_frames))
        c0 = int(0.50 * n_env_frames)
        c1 = max(c0 + 1, int(0.85 * n_env_frames))
        intro_rms = math.sqrt(sum(r * r for r in frame_rms[i0:i1]) / (i1 - i0))
        climax_rms = math.sqrt(sum(r * r for r in frame_rms[c0:c1]) / (c1 - c0))
        dynamic_swell_db = 20.0 * math.log10(max(climax_rms, 1e-6) / max(intro_rms, 1e-6))
    else:
        dynamic_swell_db = 0.0

    # ---- Pass 2: Onset density & BPM ----
    bpm, bpm_conf, onset_density_hz = _estimate_bpm_and_onsets(
        frame_rms, frame_hf, fps, analyzed_seconds
    )

    # ---- Pass 3: Sampled FFT windows for Spectral Centroid, Flatness, Bands, 12-bin Chroma ----
    if n_frames >= 4096:
        fft_n = 4096
    elif n_frames >= 2048:
        fft_n = 2048
    elif n_frames >= 1024:
        fft_n = 1024
    else:
        fft_n = 512

    max_windows = min(48, max(1, n_frames // fft_n))
    if max_windows == 1:
        starts = [0]
    else:
        span = max(0, n_frames - fft_n)
        starts = [int(round(span * k / float(max_windows - 1))) for k in range(max_windows)]

    half_n = fft_n // 2 + 1
    df = sr / float(fft_n)
    acc_mag = [0.0] * half_n
    acc_pow = [0.0] * half_n
    active_wins = 0
    fallback_mag = [0.0] * half_n
    fallback_pow = [0.0] * half_n
    chroma = [0.0] * 12
    fallback_chroma = [0.0] * 12

    def _accum_peak_chroma(mags_win: list[float], dst: list[float]) -> None:
        for k in range(2, half_n - 1):
            freq = k * df
            if freq < 65.0 or freq > 3520.0:
                continue
            v = mags_win[k]
            if v <= mags_win[k - 1] or v < mags_win[k + 1] or v <= 0.0:
                continue
            lm = math.log(max(mags_win[k - 1], 1e-12))
            lc = math.log(max(v, 1e-12))
            lp = math.log(max(mags_win[k + 1], 1e-12))
            denom = lm - 2.0 * lc + lp
            delta = max(-0.5, min(0.5, 0.5 * (lm - lp) / denom)) if abs(denom) > 1e-12 else 0.0
            p_freq = (k + delta) * df
            if p_freq < 65.0 or p_freq > 3520.0:
                continue
            midi = 69.0 + 12.0 * math.log2(p_freq / 440.0)
            nearest = int(round(midi))
            detune = abs(midi - nearest)
            tune_w = math.exp(-((detune / 0.22) ** 2))
            dens_w = 1.0 / math.sqrt(max(1.0, p_freq / 220.0))
            dst[nearest % 12] += v * tune_w * dens_w

    for st in starts:
        win = [0.0] * fft_n
        win_e = 0.0
        end = min(n_frames, st + fft_n)
        for j in range(end - st):
            idx = (st + j) * 2
            m = 0.5 * (stereo[idx] + stereo[idx + 1])
            win[j] = m
            win_e += m * m
        mags, pows = _rfft_mag_pow(win, fft_n)
        for k in range(half_n):
            fallback_mag[k] += mags[k]
            fallback_pow[k] += pows[k]
        if win_e > 1e-8:
            for k in range(half_n):
                acc_mag[k] += mags[k]
                acc_pow[k] += pows[k]
            _accum_peak_chroma(mags, chroma)
            active_wins += 1
        else:
            _accum_peak_chroma(mags, fallback_chroma)

    if active_wins == 0:
        acc_mag = fallback_mag
        acc_pow = fallback_pow
        chroma = fallback_chroma
        active_wins = len(starts)

    inv_w = 1.0 / max(1, active_wins)
    mean_mag = [v * inv_w for v in acc_mag]
    mean_pow = [v * inv_w for v in acc_pow]

    low_e = 0.0
    mid_e = 0.0
    high_e = 0.0
    cent_num = 0.0
    cent_den = 0.0
    flat_log_sum = 0.0
    flat_lin_sum = 0.0
    flat_cnt = 0

    for k in range(1, half_n):
        freq = k * df
        pw = mean_pow[k]
        mg = mean_mag[k]
        if 30.0 <= freq < 250.0:
            low_e += pw
        elif 250.0 <= freq < 3000.0:
            mid_e += pw
        elif 3000.0 <= freq <= 10500.0:
            high_e += pw

        if 40.0 <= freq <= 10500.0:
            cent_num += freq * mg
            cent_den += mg
            flat_log_sum += math.log(max(mg, 1e-12))
            flat_lin_sum += mg
            flat_cnt += 1

    total_band = low_e + mid_e + high_e
    if total_band > 1e-18:
        low_ratio = low_e / total_band
        mid_ratio = mid_e / total_band
        high_ratio = high_e / total_band
    else:
        low_ratio, mid_ratio, high_ratio = 0.33, 0.34, 0.33

    spectral_centroid_hz = (cent_num / cent_den) if cent_den > 1e-12 else 1200.0
    if flat_cnt > 0 and flat_lin_sum > 1e-12:
        geo_mean = math.exp(flat_log_sum / flat_cnt)
        arith_mean = flat_lin_sum / flat_cnt
        spectral_flatness = max(0.0, min(1.0, geo_mean / arith_mean))
    else:
        spectral_flatness = 0.0

    c_sum = sum(chroma)
    if c_sum > 1e-18:
        chroma_norm = [round(v / c_sum, 4) for v in chroma]
    else:
        chroma_norm = [round(1.0 / 12.0, 4)] * 12

    key_root, key_scale, key_label, suggested_mode, key_conf = _estimate_key_and_mode(chroma_norm)

    # ---- Descriptors ----
    if spectral_centroid_hz < 1100.0:
        brightness = "warm"
    elif spectral_centroid_hz > 2200.0:
        brightness = "bright"
    else:
        brightness = "balanced"

    if onset_density_hz < 1.2:
        rhythm_desc = "ambient"
    elif onset_density_hz > 3.2 or (bpm >= 126 and bpm_conf >= 0.45 and onset_density_hz >= 1.75):
        rhythm_desc = "driving"
    else:
        rhythm_desc = "mid-groove"

    if stereo_width < 0.14:
        space_desc = "dry"
    elif stereo_width > 0.42:
        space_desc = "wide"
    else:
        space_desc = "studio"

    if dynamic_swell_db >= 4.5:
        dynamics_desc = "cinematic-swell"
    elif crest_factor_db < 8.5:
        dynamics_desc = "compressed"
    else:
        dynamics_desc = "expressive"

    recommended_mode = "sfx" if full_duration < SFX_DURATION_THRESHOLD_SECONDS else "instrumental"

    # ---- Pass 4: Zero-Dependency Segmented Temporal Energy / Novelty MIR ----
    left_ch = stereo[0::2]
    right_ch = stereo[1::2]
    temporal = _analyze_temporal_segments(
        left_ch,
        right_ch,
        sr,
        bpm if bpm_conf >= 0.25 else None,
        analyzed_seconds,
    )

    # ---- Pass 5: Zero-Dependency Beat-Synchronous 12-TET Chord Progression MIR ----
    chord_progression = detect_chord_progression(
        stereo,
        sr,
        bpm=bpm,
        bpm_confidence=bpm_conf,
        key_root=key_root,
        key_scale=key_scale,
        frame_rms=frame_rms,
        frame_hf=frame_hf,
        fps=fps,
        analyzed_seconds=analyzed_seconds,
        recommended_mode=recommended_mode,
    )

    return {
        "duration_seconds": round(full_duration, 2),
        "analyzed_seconds": round(analyzed_seconds, 2),
        "bpm": bpm,
        "bpm_confidence": bpm_conf,
        "key_root": key_root,
        "key_scale": key_scale,
        "key_label": key_label,
        "suggested_mode": suggested_mode,
        "key_confidence": key_conf,
        "chroma": chroma_norm,
        "chord_progression": chord_progression,
        "energy_curve": temporal["energy_curve"],
        "segment_profile": temporal["segment_profile"],
        "metrics": {
            "spectral_centroid_hz": round(spectral_centroid_hz, 1),
            "spectral_flatness": round(spectral_flatness, 4),
            "low_band_ratio": round(low_ratio, 4),
            "mid_band_ratio": round(mid_ratio, 4),
            "high_band_ratio": round(high_ratio, 4),
            "onset_density_hz": round(onset_density_hz, 2),
            "stereo_width": round(stereo_width, 4),
            "rms_dbfs": round(rms_dbfs, 2),
            "crest_factor_db": round(crest_factor_db, 2),
            "dynamic_swell_db": round(dynamic_swell_db, 2),
        },
        "descriptors": {
            "brightness": brightness,
            "rhythm": rhythm_desc,
            "space": space_desc,
            "dynamics": dynamics_desc,
        },
        "recommended_mode": recommended_mode,
    }


_NOTE_TO_SEMITONE: dict[str, int] = {
    "c": 0, "b#": 0,
    "c#": 1, "db": 1,
    "d": 2,
    "d#": 3, "eb": 3,
    "e": 4, "fb": 4,
    "f": 5, "e#": 5,
    "f#": 6, "gb": 6,
    "g": 7,
    "g#": 8, "ab": 8,
    "a": 9,
    "a#": 10, "bb": 10,
    "b": 11, "cb": 11,
}

_FLAT_NOTE_NAMES: tuple[str, ...] = ("C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B")
_SHARP_NOTE_NAMES: tuple[str, ...] = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
_FLAT_KEY_SIGNATURES: frozenset[tuple[int, str]] = frozenset({
    (5, "major"), (10, "major"), (3, "major"), (8, "major"), (1, "major"), (6, "major"),
    (2, "minor"), (7, "minor"), (0, "minor"), (5, "minor"), (10, "minor"), (3, "minor"),
    (0, "major"), (9, "minor"),
})

_ROMAN_MAJOR_BY_INTERVAL: tuple[str, ...] = (
    "I", "bII", "II", "bIII", "III", "IV", "#IV", "V", "bVI", "VI", "bVII", "VII",
)

# Canonical progression archetypes matched against Roman numeral cycles (exact or cyclic rotation)
_CHORD_ARCHETYPES: tuple[tuple[str, tuple[str, ...], str, str], ...] = (
    ("royal-road", ("IV", "V", "iii", "vi"), "Royal Road Progression", "王道进行"),
    ("pop-four-chord", ("I", "V", "vi", "IV"), "Pop Four-Chord", "流行四和弦"),
    ("pop-four-chord", ("vi", "IV", "I", "V"), "Pop Four-Chord", "流行四和弦"),
    ("citypop-turnaround", ("ii", "V", "iii", "vi"), "City Pop / Jazz Turnaround", "都会流行转调进行"),
    ("minor-epic", ("i", "bVI", "bVII", "V"), "Minor Epic Cadence", "小调史诗终止进行"),
    ("minor-epic", ("i", "bVI", "bVII", "i"), "Epic Minor Loop", "史诗小调循环"),
    ("minor-epic", ("i", "bVI", "bVII"), "Epic Minor Loop", "史诗小调循环"),
    ("minor-epic", ("i", "bVI", "bIII", "bVII"), "Epic Minor Loop", "史诗小调循环"),
    ("andalusian", ("i", "bVII", "bVI", "V"), "Andalusian Cadence", "安达卢西亚进行"),
    ("jazz-ii-v-i", ("ii", "V", "I"), "Jazz ii–V–I", "爵士 II–V–I"),
    ("rock-mixolydian", ("I", "bVII", "IV"), "Mixolydian Rock", "摇滚降七级进行"),
    ("rock-mixolydian", ("I", "bVII", "IV", "I"), "Mixolydian Rock", "摇滚降七级进行"),
    ("canon-descent", ("I", "V", "vi", "iii", "IV", "I", "IV", "V"), "Canon Progression", "卡农进行"),
)


def _build_triad_templates() -> list[tuple[int, str, list[float]]]:
    """Build 24 L2-normalized Major (0..11) and Minor (12..23) triad templates."""
    templates: list[tuple[int, str, list[float]]] = []
    for quality, third_iv in (("major", 4), ("minor", 3)):
        for root in range(12):
            vec = [0.0] * 12
            vec[root] = 1.0
            vec[(root + third_iv) % 12] = 0.85
            vec[(root + 7) % 12] = 0.80
            norm = math.sqrt(sum(v * v for v in vec))
            templates.append((root, quality, [v / norm for v in vec]))
    return templates


_TRIAD_TEMPLATES: list[tuple[int, str, list[float]]] = _build_triad_templates()


def _empty_chord_progression() -> dict[str, Any]:
    return {
        "available": False,
        "chords": [],
        "roman": [],
        "summary": "",
        "roman_summary": "",
        "confidence": 0.0,
        "confidence_pct": 0,
        "confidence_level": "low",
        "metrics": {
            "template_fit": 0.0,
            "template_margin": 0.0,
            "harmonic_ratio": 0.0,
            "loop_consistency": 0.0,
            "unique_chords": 0,
            "beat_slots": 0,
        },
        "pattern_id": None,
        "pattern_en": None,
        "pattern_zh": None,
        "segments": [],
    }


def _chord_label(root: int, quality: str, use_flats: bool) -> str:
    names = _FLAT_NOTE_NAMES if use_flats else _SHARP_NOTE_NAMES
    base = names[root % 12]
    return f"{base}m" if quality == "minor" else base


def _chord_roman(root: int, quality: str, key_root_idx: int) -> str:
    iv = (root - key_root_idx) % 12
    base = _ROMAN_MAJOR_BY_INTERVAL[iv]
    if quality == "minor":
        # Preserve accidental prefix ('b' or '#') while lowercasing Roman numerals
        if base.startswith(("b", "#")):
            return base[0] + base[1:].lower()
        return base.lower()
    return base


def _diatonic_triad_states(key_root_idx: int, key_scale: str) -> set[int]:
    """Return triad state indices (0..11 major, 12..23 minor) diatonic to key_root/key_scale."""
    states: set[int] = set()
    if str(key_scale or "").lower() == "minor":
        # Natural minor diatonic triads + harmonic-minor dominant V
        for iv, qual in ((0, "minor"), (3, "major"), (5, "minor"), (7, "minor"), (7, "major"), (8, "major"), (10, "major")):
            r = (key_root_idx + iv) % 12
            states.add(r if qual == "major" else 12 + r)
    else:
        # Major diatonic triads
        for iv, qual in ((0, "major"), (2, "minor"), (4, "minor"), (5, "major"), (7, "major"), (9, "minor")):
            r = (key_root_idx + iv) % 12
            states.add(r if qual == "major" else 12 + r)
    return states


def _match_chord_archetype(roman_seq: Sequence[str]) -> tuple[str | None, str | None, str | None, int]:
    """Match a Roman numeral cycle (or any cyclic rotation) against canonical progressions.

    Returns (pattern_id, pattern_en, pattern_zh, rotation_offset) where rotation_offset
    aligns roman_seq[rot:] + roman_seq[:rot] to the canonical pattern start.
    """
    n = len(roman_seq)
    if n < 3:
        return None, None, None, 0
    seq = tuple(roman_seq)
    for pat_id, pat_roman, pat_en, pat_zh in _CHORD_ARCHETYPES:
        if len(pat_roman) != n:
            continue
        for rot in range(n):
            if seq[rot:] + seq[:rot] == pat_roman:
                return pat_id, pat_en, pat_zh, rot
    return None, None, None, 0


def _rotate_for_archetype(
    chords: list[str],
    romans: list[str],
) -> tuple[list[str], list[str], tuple[str | None, str | None, str | None]]:
    pat_id, pat_en, pat_zh, rot = _match_chord_archetype(romans)
    if pat_id and rot:
        return chords[rot:] + chords[:rot], romans[rot:] + romans[:rot], (pat_id, pat_en, pat_zh)
    return chords, romans, (pat_id, pat_en, pat_zh)


def _extract_dominant_progression(
    merged_segments: list[dict[str, Any]],
) -> tuple[list[str], list[str], float, tuple[str | None, str | None, str | None]]:
    """Extract the dominant repeating 2–8 chord loop (or primary phrase) and its loop consistency."""
    harmonic = [seg for seg in merged_segments if seg.get("chord") and seg["chord"] != "N"]
    if not harmonic:
        return [], [], 0.0, (None, None, None)

    # Collapse consecutive identical chords (in case N gaps separated the same chord)
    seq: list[dict[str, Any]] = []
    for seg in harmonic:
        if seq and seq[-1]["chord"] == seg["chord"]:
            seq[-1] = {
                **seq[-1],
                "beats": seq[-1]["beats"] + seg["beats"],
                "confidence": 0.5 * (seq[-1]["confidence"] + seg["confidence"]),
            }
        else:
            seq.append(dict(seg))

    chords = [s["chord"] for s in seq]
    romans = [s["roman"] for s in seq]
    n = len(chords)

    if n == 1:
        return chords[:1], romans[:1], 0.45, (None, None, None)

    best_score = -1.0
    best_cycle_chords: list[str] = []
    best_cycle_romans: list[str] = []
    best_coverage = 0.0

    # Search candidate loop lengths favoring standard 4-chord, 3-chord, 2-chord, 6/8-chord cycles
    length_priors = {4: 1.15, 3: 1.05, 6: 1.04, 8: 1.06, 2: 0.94, 5: 0.95, 7: 0.94}
    for length in (4, 3, 6, 8, 2, 5, 7):
        if n < length * 2:
            continue
        # Canonicalize cyclic rotations so identical loops shifted by 1-2 chords accumulate together
        rot_groups: dict[tuple[str, ...], list[tuple[int, tuple[str, ...], tuple[str, ...]]]] = {}
        for i in range(n - length + 1):
            window_c = tuple(chords[i : i + length])
            window_r = tuple(romans[i : i + length])
            if len(set(window_c)) < 2:
                continue
            # Avoid picking a doubled 2-chord loop (e.g. A-B-A-B) as a 4-chord loop
            if length % 2 == 0 and window_c[: length // 2] == window_c[length // 2 :]:
                continue
            # Canonical rotation key (lexicographically smallest cyclic shift)
            canon = min(window_c[r:] + window_c[:r] for r in range(length))
            rot_groups.setdefault(canon, []).append((i, window_c, window_r))

        for _canon, occs in rot_groups.items():
            # Count non-overlapping occurrences
            non_overlap: list[tuple[int, tuple[str, ...], tuple[str, ...]]] = []
            last_end = -1
            for idx, wc, wr in occs:
                if idx >= last_end:
                    non_overlap.append((idx, wc, wr))
                    last_end = idx + length
            if len(non_overlap) < 2:
                continue
            coverage = min(1.0, (len(non_overlap) * length) / float(n))
            mean_c = sum(
                seq[idx + k]["confidence"]
                for idx, _, _ in non_overlap
                for k in range(length)
            ) / float(len(non_overlap) * length)
            # Pick the most frequent concrete starting phase (breaking ties by earliest appearance)
            phase_counts: dict[tuple[str, ...], int] = {}
            phase_map: dict[tuple[str, ...], tuple[tuple[str, ...], tuple[str, ...]]] = {}
            for _idx, wc, wr in non_overlap:
                phase_counts[wc] = phase_counts.get(wc, 0) + 1
                phase_map.setdefault(wc, (wc, wr))
            top_phase = max(phase_counts.items(), key=lambda kv: kv[1])[0]
            rep_c, rep_r = phase_map[top_phase]

            # Slight boost if this cycle matches a canonical progression archetype
            arch_id, _, _, _ = _match_chord_archetype(rep_r)
            arch_boost = 1.12 if arch_id else 1.0
            score = coverage * (0.65 + 0.35 * mean_c) * length_priors.get(length, 1.0) * arch_boost
            if score > best_score:
                best_score = score
                best_cycle_chords = list(rep_c)
                best_cycle_romans = list(rep_r)
                best_coverage = coverage

    if best_cycle_chords:
        rot_c, rot_r, arch = _rotate_for_archetype(best_cycle_chords, best_cycle_romans)
        return rot_c, rot_r, round(best_coverage, 3), arch

    # Through-composed fallback: pick highest-confidence contiguous phrase of length min(4, n)
    take_len = min(4, n)
    best_start = 0
    best_phrase_score = -1.0
    for i in range(n - take_len + 1):
        sl = seq[i : i + take_len]
        uniq = len({s["chord"] for s in sl})
        avg_c = sum(s["confidence"] for s in sl) / float(take_len)
        sc = avg_c * (0.7 + 0.3 * (uniq / float(take_len)))
        if sc > best_phrase_score:
            best_phrase_score = sc
            best_start = i
    phrase_c, phrase_r, arch = _rotate_for_archetype(
        chords[best_start : best_start + take_len],
        romans[best_start : best_start + take_len],
    )
    loop_consistency = round(0.35 * min(1.0, len(set(phrase_c)) / 4.0), 3)
    return phrase_c, phrase_r, loop_consistency, arch


def detect_chord_progression(
    stereo: array.array,
    sr: int,
    *,
    bpm: float,
    bpm_confidence: float,
    key_root: str,
    key_scale: str,
    frame_rms: Sequence[float],
    frame_hf: Sequence[float],
    fps: float,
    analyzed_seconds: float,
    recommended_mode: str = "instrumental",
) -> dict[str, Any]:
    """Pure-CPU beat-synchronous 12-TET chord progression detector with 4-factor confidence."""
    if recommended_mode == "sfx" or analyzed_seconds < 4.0:
        return _empty_chord_progression()
    n_frames = len(stereo) // 2
    if n_frames < 2048 or sr < 4000:
        return _empty_chord_progression()

    # Decimate stereo -> mono to ~11-12 kHz for crisp 5.4 Hz FFT bins at 2048 points
    if sr >= 40000:
        decim = 4
    elif sr >= 20000:
        decim = 2
    else:
        decim = 1
    eff_sr = sr / float(decim)
    mono_len = n_frames // decim
    if mono_len < 1024:
        return _empty_chord_progression()

    if decim == 1:
        mono = [0.5 * (stereo[i * 2] + stereo[i * 2 + 1]) for i in range(mono_len)]
    elif decim == 2:
        mono = [
            0.25 * (stereo[i * 4] + stereo[i * 4 + 1] + stereo[i * 4 + 2] + stereo[i * 4 + 3])
            for i in range(mono_len)
        ]
    else:
        inv_d = 0.5 / float(decim)
        mono = []
        for i in range(mono_len):
            base = i * decim * 2
            acc = 0.0
            for k in range(decim):
                acc += stereo[base + k * 2] + stereo[base + k * 2 + 1]
            mono.append(acc * inv_d)

    fft_n = 2048 if mono_len >= 2048 else 1024
    half_n = fft_n // 2 + 1
    df = eff_sr / float(fft_n)

    # Beat grid & phase alignment from onset flux
    eff_bpm = float(bpm) if (bpm and 45.0 <= float(bpm) <= 220.0 and bpm_confidence >= 0.25) else 120.0
    beat_sec = 60.0 / eff_bpm
    phase_s = 0.0
    n_env = len(frame_rms)
    if n_env >= 20 and fps > 0.0:
        onset_env = [0.0] * n_env
        for idx in range(1, n_env):
            dr = max(0.0, float(frame_rms[idx]) - float(frame_rms[idx - 1]))
            hf_v = float(frame_hf[idx]) if idx < len(frame_hf) else 0.0
            onset_env[idx] = dr + 0.35 * hf_v
        best_phase_score = -1.0
        for p_idx in range(12):
            cand_phase = (p_idx / 12.0) * beat_sec
            sc = 0.0
            t = cand_phase
            while t < analyzed_seconds:
                e_idx = int(round(t * fps))
                if 0 <= e_idx < n_env:
                    sc += onset_env[e_idx]
                t += beat_sec
            if sc > best_phase_score:
                best_phase_score = sc
                phase_s = cand_phase

    beats_per_slot = 1
    slot_sec = beat_sec * beats_per_slot
    n_slots = int((analyzed_seconds - phase_s) // slot_sec)
    if n_slots < 2:
        phase_s = 0.0
        n_slots = max(2, int(analyzed_seconds // slot_sec))
    n_slots = min(96, n_slots)
    if n_slots < 2:
        return _empty_chord_progression()

    # Sample 1 centered window per beat slot (at 52% to stay off beat-onset drum transients)
    slot_full: list[list[float]] = []
    slot_bass: list[list[float]] = []
    slot_energy: list[float] = []
    slot_flatness: list[float] = []

    def _window_chroma(center_sec: float) -> tuple[list[float], list[float], float, float]:
        center_idx = int(round(center_sec * eff_sr))
        start = max(0, min(mono_len - fft_n, center_idx - fft_n // 2))
        win = mono[start : start + fft_n]
        win_e = sum(x * x for x in win) / float(fft_n)
        if win_e <= 1e-10:
            return [0.0] * 12, [0.0] * 12, 0.0, 1.0
        mags, _pows = _rfft_mag_pow(win, fft_n)
        full_c = [0.0] * 12
        bass_c = [0.0] * 12
        log_sum = 0.0
        lin_sum = 0.0
        cnt = 0
        for k in range(2, half_n - 1):
            freq = k * df
            if freq < 65.0 or freq > 3520.0:
                continue
            v = mags[k]
            if v > 0.0:
                log_sum += math.log(max(v, 1e-12))
                lin_sum += v
                cnt += 1
            if v <= mags[k - 1] or v < mags[k + 1] or v <= 0.0:
                continue
            lm = math.log(max(mags[k - 1], 1e-12))
            lc = math.log(max(v, 1e-12))
            lp = math.log(max(mags[k + 1], 1e-12))
            denom = lm - 2.0 * lc + lp
            delta = max(-0.5, min(0.5, 0.5 * (lm - lp) / denom)) if abs(denom) > 1e-12 else 0.0
            p_freq = (k + delta) * df
            if p_freq < 65.0 or p_freq > 3520.0:
                continue
            midi = 69.0 + 12.0 * math.log2(p_freq / 440.0)
            nearest = int(round(midi))
            detune = abs(midi - nearest)
            tune_w = math.exp(-((detune / 0.22) ** 2))
            dens_w = 1.0 / math.sqrt(max(1.0, p_freq / 220.0))
            pc = nearest % 12
            val = v * tune_w * dens_w
            full_c[pc] += val
            if p_freq <= 260.0:
                bass_c[pc] += v * tune_w
        if cnt > 0 and lin_sum > 1e-12:
            flat = max(0.0, min(1.0, math.exp(log_sum / cnt) / (lin_sum / cnt)))
        else:
            flat = 1.0
        return full_c, bass_c, win_e, flat

    for s_idx in range(n_slots):
        t0 = phase_s + s_idx * slot_sec
        c1, b1, e1, f1 = _window_chroma(t0 + 0.52 * slot_sec)
        slot_full.append(c1)
        slot_bass.append(b1)
        slot_energy.append(e1)
        slot_flatness.append(f1)

    peak_slot_energy = max(slot_energy) if slot_energy else 0.0
    if peak_slot_energy <= 1e-9:
        return _empty_chord_progression()

    raw_root = str(key_root or "C").strip().replace("♯", "#").replace("♭", "b").lower()
    key_root_idx = _NOTE_TO_SEMITONE.get(raw_root, 0)
    if "#" in raw_root:
        use_flats = False
    elif "b" in raw_root:
        use_flats = True
    else:
        use_flats = (key_root_idx, str(key_scale or "major").lower()) in _FLAT_KEY_SIGNATURES
    diatonic_states = _diatonic_triad_states(key_root_idx, key_scale)

    # Compute emissions for 24 triads + state 24 ('N' no-chord)
    n_states = 25
    emissions: list[list[float]] = []
    raw_cos_mat: list[list[float]] = []
    slot_margins: list[float] = []
    slot_active_pcs: list[int] = []
    non_silent_slots = 0

    for s_idx in range(n_slots):
        fc = slot_full[s_idx]
        bc = slot_bass[s_idx]
        en = slot_energy[s_idx]
        fl = slot_flatness[s_idx]
        is_quiet = en < 0.04 * peak_slot_energy
        if not is_quiet:
            non_silent_slots += 1

        f_l2 = math.sqrt(sum(v * v for v in fc))
        f_sum = sum(fc)
        f_max = max(fc) if fc else 0.0
        peakiness = (f_max / (f_sum / 12.0)) if f_sum > 1e-12 else 0.0
        active_pcs = sum(1 for v in fc if f_max > 1e-12 and v >= 0.14 * f_max)
        slot_active_pcs.append(active_pcs)

        b_sum = sum(bc)
        b_norm = [v / b_sum for v in bc] if b_sum > 1e-12 else [0.0] * 12
        b_clear = b_sum > 1e-12 and max(b_norm) >= 0.28

        em = [0.0] * n_states
        rcos = [0.0] * 24
        unbiased_scores: list[float] = []

        if f_l2 > 1e-12 and f_max > 1e-12 and not is_quiet:
            # Gentle log compression balances chord tones without boosting quiet overtone bleed
            fc_comp = [math.log1p(3.0 * (v / f_max)) for v in fc]
            fc_l2 = math.sqrt(sum(v * v for v in fc_comp))
            f_unit = [v / fc_l2 for v in fc_comp] if fc_l2 > 1e-12 else [0.0] * 12
            for st_idx, (root, quality, tmpl) in enumerate(_TRIAD_TEMPLATES):
                cos_v = sum(f_unit[p] * tmpl[p] for p in range(12))
                rcos[st_idx] = cos_v
                third_iv = 4 if quality == "major" else 3
                bass_bonus = 0.0
                if b_clear:
                    bass_bonus = (
                        0.06 * b_norm[root]
                        + 0.03 * (b_norm[(root + third_iv) % 12] + b_norm[(root + 7) % 12])
                    )
                unbiased = cos_v + bass_bonus
                unbiased_scores.append(unbiased)
                diatonic_bonus = 0.035 if st_idx in diatonic_states else 0.0
                em[st_idx] = unbiased + diatonic_bonus

            unbiased_scores.sort(reverse=True)
            margin = (unbiased_scores[0] - unbiased_scores[1]) if len(unbiased_scores) >= 2 else 0.0
        else:
            margin = 0.0
        slot_margins.append(margin)

        # No-chord ('N') emission: wins on silence, broadband noise, or flat unpitched percussion
        if is_quiet or fl > 0.48 or peakiness < 1.35 or f_l2 <= 1e-12:
            em[24] = 0.92
        else:
            em[24] = 0.56
        emissions.append(em)
        raw_cos_mat.append(rcos)

    # Viterbi HMM decoding with self-transition stay bonus (at 1-beat resolution)
    stay_bonus = 0.22
    n_switch_penalty = -0.04
    dp = [emissions[0][st] for st in range(n_states)]
    backptr: list[list[int]] = [[0] * n_states for _ in range(n_slots)]

    for s_idx in range(1, n_slots):
        new_dp = [-1e9] * n_states
        prev_best_val = max(dp)
        prev_best_idx = dp.index(prev_best_val)
        # Also track best non-N state for O(S) Viterbi transitions
        prev_harm_idx = max(range(24), key=lambda k: dp[k])
        prev_harm_val = dp[prev_harm_idx]
        prev_n_val = dp[24]

        for cur in range(n_states):
            em_v = emissions[s_idx][cur]
            if cur == 24:
                stay_sc = prev_n_val + stay_bonus
                switch_sc = prev_harm_val + n_switch_penalty
                if stay_sc >= switch_sc:
                    new_dp[cur] = stay_sc + em_v
                    backptr[s_idx][cur] = 24
                else:
                    new_dp[cur] = switch_sc + em_v
                    backptr[s_idx][cur] = prev_harm_idx
            else:
                stay_sc = dp[cur] + stay_bonus
                best_prev_idx = prev_best_idx
                best_prev_sc = prev_best_val + (n_switch_penalty if prev_best_idx == 24 else 0.0)
                if prev_harm_val > best_prev_sc:
                    best_prev_sc = prev_harm_val
                    best_prev_idx = prev_harm_idx
                if stay_sc >= best_prev_sc:
                    new_dp[cur] = stay_sc + em_v
                    backptr[s_idx][cur] = cur
                else:
                    new_dp[cur] = best_prev_sc + em_v
                    backptr[s_idx][cur] = best_prev_idx
        dp = new_dp

    decoded = [0] * n_slots
    decoded[n_slots - 1] = max(range(n_states), key=lambda k: dp[k])
    for s_idx in range(n_slots - 2, -1, -1):
        decoded[s_idx] = backptr[s_idx + 1][decoded[s_idx + 1]]

    # Aggregate into timed segments and collect calibration stats
    segments: list[dict[str, Any]] = []
    harm_cos_vals: list[float] = []
    harm_margin_vals: list[float] = []
    harm_pcs_vals: list[int] = []

    def _state_names(st: int) -> tuple[str, str]:
        if st == 24:
            return "N", "N"
        root, quality, _ = _TRIAD_TEMPLATES[st]
        return _chord_label(root, quality, use_flats), _chord_roman(root, quality, key_root_idx)

    cur_st = decoded[0]
    seg_start_idx = 0
    for s_idx in range(1, n_slots + 1):
        if s_idx == n_slots or decoded[s_idx] != cur_st:
            chord_str, roman_str = _state_names(cur_st)
            sl_count = s_idx - seg_start_idx
            t0 = round(phase_s + seg_start_idx * slot_sec, 2)
            t1 = round(min(analyzed_seconds, phase_s + s_idx * slot_sec), 2)
            if cur_st < 24:
                seg_cos = sum(raw_cos_mat[k][cur_st] for k in range(seg_start_idx, s_idx)) / float(sl_count)
                seg_mar = sum(slot_margins[k] for k in range(seg_start_idx, s_idx)) / float(sl_count)
                for k in range(seg_start_idx, s_idx):
                    harm_cos_vals.append(raw_cos_mat[k][cur_st])
                    harm_margin_vals.append(slot_margins[k])
                    harm_pcs_vals.append(slot_active_pcs[k])
                seg_conf = max(0.0, min(1.0, 0.55 * ((seg_cos - 0.52) / 0.36) + 0.45 * ((seg_mar - 0.015) / 0.16)))
            else:
                seg_cos = 0.0
                seg_mar = 0.0
                seg_conf = 0.0
            segments.append({
                "start_s": t0,
                "end_s": t1,
                "beats": sl_count * beats_per_slot,
                "chord": chord_str,
                "roman": roman_str,
                "confidence": round(seg_conf, 3),
                "margin": round(seg_mar, 4),
            })
            if s_idx < n_slots:
                cur_st = decoded[s_idx]
                seg_start_idx = s_idx

    harmonic_slots = len(harm_cos_vals)
    harmonic_ratio = harmonic_slots / float(max(1, non_silent_slots))
    if harmonic_slots == 0 or harmonic_ratio < 0.15:
        return _empty_chord_progression()

    chords, romans, loop_consistency, (pat_id, pat_en, pat_zh) = _extract_dominant_progression(segments)
    if not chords:
        return _empty_chord_progression()

    mean_cos = sum(harm_cos_vals) / float(harmonic_slots)
    mean_margin = sum(harm_margin_vals) / float(harmonic_slots)
    mean_pcs = sum(harm_pcs_vals) / float(harmonic_slots)

    fit_score = max(0.0, min(1.0, (mean_cos - 0.52) / 0.36))
    margin_score = max(0.0, min(1.0, (mean_margin - 0.015) / 0.16))
    mono_scale = 0.55 if mean_pcs < 1.6 else 1.0

    raw_conf = (
        0.35 * fit_score
        + 0.30 * margin_score
        + 0.20 * min(1.0, harmonic_ratio)
        + 0.15 * min(1.0, loop_consistency)
    ) * mono_scale
    confidence = round(max(0.0, min(1.0, raw_conf)), 3)
    if confidence < 0.15:
        return _empty_chord_progression()

    confidence_pct = int(round(confidence * 100.0))
    if confidence >= 0.70:
        confidence_level = "high"
    elif confidence >= 0.45:
        confidence_level = "medium"
    else:
        confidence_level = "low"

    summary = " → ".join(chords)
    roman_summary = " – ".join(romans)

    return {
        "available": True,
        "chords": chords,
        "roman": romans,
        "summary": summary,
        "roman_summary": roman_summary,
        "confidence": confidence,
        "confidence_pct": confidence_pct,
        "confidence_level": confidence_level,
        "metrics": {
            "template_fit": round(fit_score, 3),
            "template_margin": round(margin_score, 3),
            "harmonic_ratio": round(min(1.0, harmonic_ratio), 3),
            "loop_consistency": round(min(1.0, loop_consistency), 3),
            "unique_chords": len(set(chords)),
            "beat_slots": n_slots,
        },
        "pattern_id": pat_id,
        "pattern_en": pat_en,
        "pattern_zh": pat_zh,
        "segments": segments[:32],
    }

_INTERVAL_LABELS: tuple[str, ...] = (
    "1", "b2", "2", "b3", "3", "4", "#4", "5", "b6", "6", "b7", "#7",
)

_MODAL_SCALE_TABLE: dict[str, tuple[int, ...]] = {
    **MODE_SCALE_INTERVALS,
    "minor-pentatonic": (0, 3, 5, 7, 10),
    "japanese-yo": (0, 2, 5, 7, 9),
}

_FALLBACK_MODE_LABELS: dict[str, tuple[str, str]] = {
    "minor-pentatonic": ("Minor pentatonic scale (1-b3-4-5-b7)", "小调五声音阶 (Minor Pentatonic)"),
    "japanese-yo": ("Japanese Yo pentatonic scale (1-2-4-5-6)", "日本传统·阳旋法 (Yo Scale)"),
}

_MINOR_7_MODES: tuple[str, ...] = (
    "aeolian", "dorian", "phrygian", "harmonic-minor", "ukrainian-dorian",
)
_MAJOR_7_MODES: tuple[str, ...] = ("ionian", "lydian", "mixolydian")
_ETHNIC_5_MINOR_MODES: tuple[str, ...] = (
    "japanese-hirajoshi", "japanese-miyakobushi", "chinese-yu", "chinese-shang",
)
_ETHNIC_5_MAJOR_MODES: tuple[str, ...] = (
    "chinese-gong", "chinese-zhi", "japanese-ryukyu", "japanese-yo",
)
_CHARACTERISTIC_INTERVALS: tuple[str, ...] = ("b2", "2", "4", "#4", "b6", "6", "b7", "#7")


def _mode_labels(mode_id: str) -> tuple[str, str]:
    entry = _MODE_BY_ID.get(mode_id)
    if entry:
        return str(entry.get("en") or mode_id), str(entry.get("zh-CN") or mode_id)
    return _FALLBACK_MODE_LABELS.get(mode_id, (mode_id, mode_id))


def analyze_modal_scale_profile(
    chroma: Sequence[float],
    key_root: str,
    key_scale: str,
    *,
    detected_genres: Sequence[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Fit a 12-TET chromagram against 19+ modal & ethnic scales and detect hybrid tension traits."""
    raw_root = str(key_root or "C").strip().replace("♯", "#").replace("♭", "b").lower()
    root_idx = _NOTE_TO_SEMITONE.get(raw_root, 0)

    vals = [max(0.0, float(v)) for v in (chroma or [])[:12]]
    if len(vals) < 12:
        vals.extend([0.0] * (12 - len(vals)))
    total = sum(vals)
    if total > 1e-12:
        norm = [v / total for v in vals]
    else:
        norm = [1.0 / 12.0] * 12

    rel_pct = [norm[(root_idx + iv) % 12] * 100.0 for iv in range(12)]
    intervals_pct: dict[str, float] = {
        lbl: round(rel_pct[iv], 1) for iv, lbl in enumerate(_INTERVAL_LABELS)
    }

    def _score_mode(mode_id: str) -> tuple[float, float]:
        ivs = _MODAL_SCALE_TABLE[mode_id]
        in_scale = sum(rel_pct[iv] for iv in ivs)
        lift = in_scale - (len(ivs) / 12.0) * 100.0
        return in_scale, lift

    all_evaluated = (
        "ionian",
        "aeolian",
        "dorian",
        "phrygian",
        "lydian",
        "mixolydian",
        "harmonic-minor",
        "ukrainian-dorian",
        "maqam-hijaz",
        "nordic-dorian-drone",
        "japanese-hirajoshi",
        "japanese-miyakobushi",
        "japanese-yo",
        "japanese-ryukyu",
        "chinese-gong",
        "chinese-shang",
        "chinese-zhi",
        "chinese-yu",
        "minor-pentatonic",
    )
    scores: dict[str, tuple[float, float]] = {m: _score_mode(m) for m in all_evaluated}

    is_minor = str(key_scale or "").strip().lower() == "minor"
    if is_minor:
        base_7 = "aeolian"
        _, base_7_lift = scores[base_7]
        best_7 = base_7
        best_7_lift = base_7_lift
        alt_candidates: list[tuple[float, str]] = []
        for mid in ("dorian", "phrygian", "harmonic-minor", "ukrainian-dorian"):
            if mid == "dorian" and rel_pct[9] < 4.0:
                continue
            if mid == "phrygian" and rel_pct[1] < 4.0:
                continue
            if mid == "harmonic-minor" and rel_pct[11] < 4.0:
                continue
            if mid == "ukrainian-dorian" and (rel_pct[6] < 4.0 or rel_pct[9] < 4.0):
                continue
            _, lift = scores[mid]
            alt_candidates.append((lift, mid))
        alt_candidates.sort(key=lambda item: (-item[0], item[1]))
        if alt_candidates and alt_candidates[0][0] >= base_7_lift + 1.2:
            best_7 = alt_candidates[0][1]
            best_7_lift = alt_candidates[0][0]
        ethnic_pool = _ETHNIC_5_MINOR_MODES
        secondary_pool = (*_MINOR_7_MODES, "maqam-hijaz", *_ETHNIC_5_MINOR_MODES)
    else:
        base_7 = "ionian"
        _, base_7_lift = scores[base_7]
        best_7 = base_7
        best_7_lift = base_7_lift
        alt_major: list[tuple[float, str]] = []
        if rel_pct[6] >= 4.0 and rel_pct[6] > rel_pct[5] + 1.5:
            alt_major.append((scores["lydian"][1], "lydian"))
        if rel_pct[10] >= 4.0 and rel_pct[10] > rel_pct[11] + 1.5:
            alt_major.append((scores["mixolydian"][1], "mixolydian"))
        alt_major.sort(key=lambda item: (-item[0], item[1]))
        if alt_major:
            best_7 = alt_major[0][1]
            best_7_lift = alt_major[0][0]
        ethnic_pool = _ETHNIC_5_MAJOR_MODES
        secondary_pool = (*_MAJOR_7_MODES, *_ETHNIC_5_MAJOR_MODES)

    genre_map: dict[str, float] = {}
    for g in detected_genres or []:
        if isinstance(g, dict):
            gkey = str(g.get("key") or "").strip().lower()
            try:
                gconf = float(g.get("confidence") or 0.0)
            except (TypeError, ValueError):
                gconf = 0.0
            if gkey and gconf > genre_map.get(gkey, 0.0):
                genre_map[gkey] = gconf
    has_ethnic_genre = max(
        genre_map.get("asian", 0.0),
        genre_map.get("traditional", 0.0),
        genre_map.get("folk", 0.0),
    ) >= 0.08

    # Ethnic 5-note modes only override when scale tones are genuinely active (never on bare triads
    # or 4-note seventh arpeggios) and either beat the best 7-note lift by >= +3.0% (for distinctive
    # non-Western scales with all 5 tones present) or ONNX detects asian/traditional/folk genres.
    primary_mode = best_7
    best_ethnic: tuple[float, str] | None = None
    for mid in ethnic_pool:
        if mid == "japanese-yo":
            continue  # Same interval set as canonical palette mode chinese-zhi
        ivs = _MODAL_SCALE_TABLE[mid]
        active_tones = sum(1 for iv in ivs if rel_pct[iv] >= 3.0)
        non_triad_pct = sum(rel_pct[iv] for iv in ivs if iv not in (0, 3, 4, 7))
        in5, lift5 = scores[mid]
        if active_tones < 4 or non_triad_pct < 10.0:
            continue
        # Universal anhemitonic pentatonics (chinese-gong/shang/zhi/yu) are rotations of the same
        # 5-note set used across Western rock/folk/pop; require ethnic genre confirmation so Western
        # acoustic folk / pop / chiptune doesn't false-trigger Chinese modes. Distinctive hemitonic
        # Japanese scales (hirajoshi / miyakobushi / ryukyu) may still trigger on pure 5-tone fit.
        is_anhemitonic_pentatonic = mid in ("chinese-gong", "chinese-shang", "chinese-zhi", "chinese-yu")
        strong_pure_5 = (
            (not is_anhemitonic_pentatonic)
            and active_tones == 5
            and (lift5 >= best_7_lift + 3.0)
            and (in5 >= 78.0)
        )
        genre_backed_5 = has_ethnic_genre and (lift5 >= 14.0)
        if strong_pure_5 or genre_backed_5:
            if best_ethnic is None or lift5 > best_ethnic[0]:
                best_ethnic = (lift5, mid)

    if best_ethnic is not None:
        primary_mode = best_ethnic[1]

    prim_in, prim_lift = scores[primary_mode]
    prim_ivs = _MODAL_SCALE_TABLE[primary_mode]

    # Secondary candidate mode (distinct interval set from primary)
    sec_candidates: list[tuple[float, int, str]] = []
    seen_iv_sets: set[tuple[int, ...]] = {prim_ivs}
    for mid in secondary_pool:
        if mid == primary_mode:
            continue
        ivs = _MODAL_SCALE_TABLE[mid]
        if ivs in seen_iv_sets:
            continue
        # Avoid suggesting a 5-note ethnic mode as secondary on bare 3-note triads
        if len(ivs) == 5:
            active_tones = sum(1 for iv in ivs if rel_pct[iv] >= 3.0)
            if active_tones < 4:
                continue
        seen_iv_sets.add(ivs)
        sec_candidates.append((scores[mid][1], len(ivs), mid))
    sec_candidates.sort(key=lambda item: (-item[0], -item[1], item[2]))

    if sec_candidates:
        secondary_mode = sec_candidates[0][2]
        secondary_lift_pct = round(scores[secondary_mode][1], 1)
    else:
        secondary_mode = "dorian" if (is_minor and primary_mode != "dorian") else ("aeolian" if is_minor else "mixolydian")
        secondary_lift_pct = round(scores[secondary_mode][1], 1)

    # Hybrid modal tension traits
    hybrid_traits: list[dict[str, str]] = []
    if primary_mode == "dorian" and intervals_pct["#7"] >= 6.5:
        hybrid_traits.append({
            "id": "raised-leading-tone",
            "en": "with raised #7 leading-tone tension",
            "zh-CN": "叠加 ♯7 和声导音张力",
        })
    if primary_mode in ("aeolian", "dorian", "harmonic-minor") and intervals_pct["b2"] >= 7.0:
        hybrid_traits.append({
            "id": "phrygian-b2-bite",
            "en": "with sharp b2 Phrygian tension",
            "zh-CN": "叠加 ♭2 弗里吉亚半音张力",
        })
    if primary_mode == "phrygian" and intervals_pct["#7"] >= 6.5:
        hybrid_traits.append({
            "id": "harmonic-leading-tone",
            "en": "with raised #7 harmonic leading-tone tension",
            "zh-CN": "叠加 ♯7 和声导音张力",
        })

    # Characteristic non-triad intervals above 6.5%
    char_pairs = [
        (intervals_pct[lbl], lbl)
        for lbl in _CHARACTERISTIC_INTERVALS
        if intervals_pct[lbl] >= 6.5
    ]
    char_pairs.sort(key=lambda item: (-item[0], item[1]))
    characteristic_intervals = [f"{lbl} ({pct:.1f}%)" for pct, lbl in char_pairs[:4]]

    primary_label_en, primary_label_zh = _mode_labels(primary_mode)
    secondary_label_en, secondary_label_zh = _mode_labels(secondary_mode)

    return {
        "primary_mode": primary_mode,
        "primary_label_en": primary_label_en,
        "primary_label_zh": primary_label_zh,
        "in_scale_pct": round(prim_in, 1),
        "lift_pct": round(prim_lift, 1),
        "secondary_mode": secondary_mode,
        "secondary_label_en": secondary_label_en,
        "secondary_label_zh": secondary_label_zh,
        "secondary_lift_pct": secondary_lift_pct,
        "characteristic_intervals": characteristic_intervals,
        "hybrid_traits": hybrid_traits,
        "intervals_pct": intervals_pct,
    }


def _build_spectral_profile(mir: dict[str, Any]) -> dict[str, Any]:
    """Summarize 3-band spectral balance, mono hardware detection, and note density."""
    metrics = mir.get("metrics") or {}
    low_ratio = float(metrics.get("low_band_ratio") or 0.0)
    mid_ratio = float(metrics.get("mid_band_ratio") or 0.0)
    high_ratio = float(metrics.get("high_band_ratio") or 0.0)
    stereo_width = float(metrics.get("stereo_width") or 0.0)
    onset_density = float(metrics.get("onset_density_hz") or 0.0)

    if low_ratio > 0.70 and mid_ratio < 0.25:
        balance_label = "sub-heavy"
    elif mid_ratio >= 0.34:
        balance_label = "lead-forward"
    elif high_ratio >= 0.22:
        balance_label = "bright-thin"
    else:
        balance_label = "balanced"

    if onset_density >= 6.0:
        note_density_label = "blistering"
    elif onset_density >= 3.2:
        note_density_label = "driving"
    elif onset_density >= 1.4:
        note_density_label = "moderate"
    else:
        note_density_label = "sparse"

    return {
        "low_pct": round(low_ratio * 100.0, 1),
        "mid_pct": round(mid_ratio * 100.0, 1),
        "high_pct": round(high_ratio * 100.0, 1),
        "balance_label": balance_label,
        "mono_hardware": bool(stereo_width < 0.03),
        "stereo_width": round(stereo_width, 4),
        "onset_density_hz": round(onset_density, 2),
        "note_density_label": note_density_label,
    }


def _preset_is_sfx(preset: dict[str, Any]) -> bool:
    return (
        str(preset.get("creation_mode") or "").lower() == "sfx"
        or str(preset.get("category") or "").lower() == "sfx-cinema-film"
    )


def _is_pure_mono_chip_signature(mir: dict[str, Any]) -> bool:
    """Detect raw mono hardware chiptune (e.g., NES 2A03 / VRC6) across all tempos including quiet ballads."""
    metrics = mir["metrics"]
    return (
        float(metrics["stereo_width"]) < 0.02
        and float(metrics["spectral_flatness"]) >= 0.50
        and float(metrics["spectral_centroid_hz"]) >= 2600.0
        and float(metrics["high_band_ratio"]) >= 0.035
        and abs(float(metrics["dynamic_swell_db"])) < 2.5
    )


def _is_dry_chip_signature(mir: dict[str, Any]) -> bool:
    """Detect dry, bright, high-flatness console chiptune signatures (NES 2A03 / VRC6)."""
    if _is_pure_mono_chip_signature(mir):
        return True
    metrics = mir["metrics"]
    desc = mir["descriptors"]
    return (
        float(metrics["stereo_width"]) < 0.05
        and float(metrics["low_band_ratio"]) < 0.65
        and float(metrics["spectral_flatness"]) >= 0.35
        and float(metrics["spectral_centroid_hz"]) >= 1700.0
        and float(metrics["onset_density_hz"]) >= 3.5
        and abs(float(metrics["dynamic_swell_db"])) < 2.0
        and desc["rhythm"] == "driving"
    )


def _neural_tagger_preset_bonus(
    preset: dict[str, Any],
    tagger_res: dict[str, Any] | None,
    mir: dict[str, Any],
) -> tuple[float, list[str], list[str]]:
    """Compute calibrated semantic bonus/penalty in [-12, +24] from neural ONNX PANNs tags/genres/moods."""
    if not tagger_res or tagger_res.get("engine") != "onnx-panns":
        return 0.0, [], []

    tags = tagger_res.get("tags") or []
    genres = tagger_res.get("genres") or []
    moods = tagger_res.get("moods") or []
    vocals = tagger_res.get("vocals") or {}

    fam_conf: dict[str, float] = {}
    inst_names_low: set[str] = set()
    for t in tags:
        fam = str(t.get("family") or "").lower()
        c = float(t.get("confidence") or 0.0)
        nm = str(t.get("name") or "").lower()
        if nm:
            inst_names_low.add(nm)
        if fam and c > fam_conf.get(fam, 0.0):
            fam_conf[fam] = c

    g_conf: dict[str, float] = {str(g.get("key") or "").lower(): float(g.get("confidence") or 0.0) for g in genres}
    m_conf: dict[str, float] = {str(m.get("key") or "").lower(): float(m.get("confidence") or 0.0) for m in moods}

    pid = str(preset.get("id") or "").lower()
    cat = str(preset.get("category") or "").lower()
    ens = str(preset.get("ensemble_id") or "").lower()
    style_en = str((preset.get("style") or {}).get("en") or "").lower()
    inst_blob = " ".join(
        str(x).lower()
        for vals in (preset.get("instruments") or {}).values()
        if isinstance(vals, list)
        for x in vals
    )
    is_vocal_preset = str(preset.get("creation_mode") or "").lower() == "vocal" or bool(
        (preset.get("expected_profile") or {}).get("vocal")
    )

    bonus = 0.0
    hits_en: list[str] = []
    hits_zh: list[str] = []

    # 1. Vocal detection alignment
    has_vocals = bool(vocals.get("has_vocals"))
    if has_vocals:
        if is_vocal_preset:
            bonus += 16.0
            hits_en.append("vocals detected")
            hits_zh.append("检出人声演唱")
        else:
            bonus -= 4.0
    elif is_vocal_preset:
        bonus -= 18.0

    # 2. Guofeng / Asian traditional flute + zither/harp/pizzicato
    has_flute = any("flute" in n for n in inst_names_low) or fam_conf.get("woodwind", 0.0) >= 0.15
    has_zither_harp = any(k in n for n in inst_names_low for k in ("zither", "guzheng", "harp", "pizzicato"))
    is_trad_asian = g_conf.get("traditional", 0.0) >= 0.08 or g_conf.get("asian", 0.0) >= 0.08
    if (has_flute and has_zither_harp) or (is_trad_asian and (has_flute or has_zither_harp)):
        if ens == "guofeng-folk-ensemble" or "guofeng" in pid:
            bonus += 22.0
            hits_en.append("neural flute/zither/traditional signature")
            hits_zh.append("神经听音检出笛箫/弹拨民族特征")
        elif ens in ("analog-synth-rig", "pop-rock-band", "nes-2a03-chip"):
            bonus -= 8.0

    # 3. Video game / 8-bit chiptune
    if g_conf.get("video-game", 0.0) >= 0.12:
        if cat in ("game-retro", "game-bgm"):
            # Distinguish pure 8-bit vs synthwave when electronic/dubstep dominates
            if g_conf.get("dubstep", 0.0) < 0.08 and g_conf.get("electronic", 0.0) < 0.22:
                bonus += 14.0 if cat == "game-retro" else 10.0
                hits_en.append("video game music signature")
                hits_zh.append("检出游戏配乐特征")
            else:
                bonus += 4.0

    # 4. CityPop / Jazz / Swing with Saxophone & Brass
    has_sax = fam_conf.get("sax", 0.0) >= 0.055
    has_brass = fam_conf.get("brass", 0.0) >= 0.055
    has_jazz_swing = g_conf.get("jazz", 0.0) >= 0.08 or g_conf.get("swing", 0.0) >= 0.10
    if has_sax or (has_brass and has_jazz_swing):
        if "citypop" in pid or "citypop" in style_en:
            bonus += 18.0
            hits_en.append("neural sax/brass jazz-pop signature")
            hits_zh.append("神经听音检出萨克斯/铜管都市律动")
        elif ens == "jazz-acoustic-salon":
            bonus += 11.0
            hits_en.append("neural jazz/brass signature")
            hits_zh.append("检出爵士铜管特征")
        elif ens == "analog-synth-rig":
            bonus -= 10.0

    # 5. Funk groove (Funk genre + Guitar + Disco/Drum machine)
    has_funk = g_conf.get("funk", 0.0) >= 0.065
    has_disco = g_conf.get("disco", 0.0) >= 0.055
    has_guitar = fam_conf.get("guitar", 0.0) >= 0.065
    if has_funk or (has_guitar and has_disco and not has_sax):
        if "funk" in pid or "funk" in style_en:
            bonus += 18.0
            hits_en.append("neural funk/guitar groove")
            hits_zh.append("神经听音检出放克吉他律动")
        elif ens == "nes-2a03-chip":
            bonus -= 8.0

    # 6. Electronic / Synthwave / Cyberpunk / Deep House / Space Ambient
    elec_score = max(
        g_conf.get("electronic", 0.0),
        g_conf.get("dubstep", 0.0),
        g_conf.get("dnb", 0.0),
        g_conf.get("edm", 0.0),
        g_conf.get("techno", 0.0),
        g_conf.get("trance", 0.0),
    )
    if elec_score >= 0.14 and not has_sax and not has_flute and not has_funk:
        if ens == "analog-synth-rig":
            bonus += 14.0
            if "synthwave" in pid and g_conf.get("dubstep", 0.0) < 0.20:
                bonus += 2.0
            elif "cyberpunk" in pid and (g_conf.get("dubstep", 0.0) >= 0.15 or g_conf.get("dnb", 0.0) >= 0.10):
                bonus += 6.0
            hits_en.append("neural electronic/synth signature")
            hits_zh.append("神经听音检出电子合成器特征")
        elif ens == "guofeng-folk-ensemble" or ens == "jazz-acoustic-salon":
            bonus -= 6.0

    # 7. Orchestral / Cinematic / New-age / Sad-Tender strings+piano+harp
    has_orch_inst = (
        fam_conf.get("strings", 0.0) >= 0.045
        or any("harp" in n for n in inst_names_low)
        or any("piano" in n for n in inst_names_low)
    )
    is_cinematic_mood = (
        g_conf.get("new-age", 0.0) >= 0.12
        or g_conf.get("classical", 0.0) >= 0.08
        or m_conf.get("sad", 0.0) >= 0.09
        or m_conf.get("tender", 0.0) >= 0.07
    )
    if has_orch_inst and is_cinematic_mood and not has_funk and not has_sax:
        if ens == "symphony-orchestra":
            bonus += 15.0
            hits_en.append("neural strings/cinematic mood")
            hits_zh.append("神经听音检出管弦/抒情配乐特征")
        elif ens == "lofi-tape-rig" and fam_conf.get("piano", 0.0) >= 0.05 and g_conf.get("electronic", 0.0) >= 0.08:
            bonus += 8.0

    # 8. Acoustic Folk / Bossa / Café Jazz (plucked/guitar/ukulele/flamenco/latin without heavy electronic)
    has_acoustic_plucked = (
        fam_conf.get("guitar", 0.0) >= 0.06
        or fam_conf.get("plucked-folk", 0.0) >= 0.07
    )
    has_folk_latin = (
        g_conf.get("folk", 0.0) >= 0.06
        or g_conf.get("flamenco", 0.0) >= 0.06
        or g_conf.get("latin", 0.0) >= 0.055
        or g_conf.get("salsa", 0.0) >= 0.10
    )
    if has_acoustic_plucked and has_folk_latin and elec_score < 0.12 and not has_flute and not has_funk:
        if ens == "jazz-acoustic-salon":
            if "folk" in pid or "guitar" in inst_blob or "bossa" in pid or "jazz" in pid:
                bonus += 12.0
                hits_en.append("neural acoustic plucked/salon groove")
                hits_zh.append("神经听音检出原声拨弦/沙龙律动")
        elif ens == "analog-synth-rig":
            bonus -= 6.0

    # 9. Lo-fi keyboard/piano + subtle electronic warmth
    if (
        fam_conf.get("piano", 0.0) >= 0.05
        and 0.06 <= g_conf.get("electronic", 0.0) <= 0.18
        and str((mir.get("descriptors") or {}).get("brightness") or "") == "warm"
    ):
        if ens == "lofi-tape-rig":
            bonus += 12.0
            hits_en.append("neural warm keyboard/lo-fi texture")
            hits_zh.append("神经听音检出温暖电钢/Lofi 质感")

    return max(-12.0, min(24.0, bonus)), hits_en[:2], hits_zh[:2]


def _match_top_presets(
    mir: dict[str, Any],
    tagger_res: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Rank built-in MUSICIAN_PRESETS against extracted MIR profile (+ optional neural CPU tagger) and return Top-3."""
    is_sfx = mir["recommended_mode"] == "sfx"
    has_neural_vocals = bool(((tagger_res or {}).get("vocals") or {}).get("has_vocals"))
    if is_sfx:
        candidates = [p for p in MUSICIAN_PRESETS if _preset_is_sfx(p)]
    elif has_neural_vocals:
        candidates = [p for p in MUSICIAN_PRESETS if not _preset_is_sfx(p)]
    else:
        candidates = [
            p
            for p in MUSICIAN_PRESETS
            if not _preset_is_sfx(p)
            and str(p.get("creation_mode") or "").lower() != "vocal"
            and not bool((p.get("expected_profile") or {}).get("vocal"))
        ]
    if not candidates:
        candidates = list(MUSICIAN_PRESETS)

    metrics = mir["metrics"]
    desc = mir["descriptors"]
    dur = float(mir["duration_seconds"])
    bpm = int(mir["bpm"])
    bpm_conf = float(mir["bpm_confidence"])
    key_scale = str(mir["key_scale"])
    suggested_mode = str(mir["suggested_mode"])

    scored: list[tuple[float, str, dict[str, Any]]] = []

    for preset in candidates:
        pid = preset["id"]
        name_zh = str((preset.get("name") or {}).get("zh-CN") or pid)
        name_en = str((preset.get("name") or {}).get("en") or pid)
        cat = str(preset.get("category") or "")

        if is_sfx:
            p_dur = float(preset.get("duration") or 3.0)
            dur_diff = abs(dur - p_dur)
            s_dur = max(0.0, 35.0 * (1.0 - dur_diff / max(3.5, p_dur + 1.5)))

            sfx_prof = str(preset.get("sfx_profile") or "impact").lower()
            sfx_style = str((preset.get("style") or {}).get("en") or "").lower()
            is_whoosh = (
                "whoosh" in pid.lower()
                or "transition" in pid.lower()
                or "whoosh" in sfx_style
                or "swoosh" in sfx_style
            )
            swell = float(metrics["dynamic_swell_db"])
            crest = float(metrics["crest_factor_db"])
            low_r = float(metrics["low_band_ratio"])
            mid_r = float(metrics["mid_band_ratio"])
            flat = float(metrics["spectral_flatness"])
            cent = float(metrics["spectral_centroid_hz"])
            width = float(metrics["stereo_width"])

            if sfx_prof == "riser":
                s_env = 30.0 if swell >= 3.0 else (18.0 if swell >= 0.0 else 8.0)
            elif is_whoosh:
                s_env = 28.0 if (flat >= 0.12 or width >= 0.25) else 18.0
            elif sfx_prof in ("impact", "sub-boom", "blast"):
                s_env = 30.0 if (crest >= 9.0 and swell <= 2.0) else (22.0 if crest >= 6.0 else 12.0)
            else:
                s_env = 20.0

            if is_whoosh:
                s_spec = 35.0 if (cent >= 1100.0 or flat >= 0.15) else 20.0
            elif sfx_prof == "sub-boom":
                s_spec = 35.0 if low_r >= 0.45 else (24.0 if low_r >= 0.28 else 15.0)
            elif sfx_prof in ("impact", "blast"):
                s_spec = 35.0 if (low_r >= 0.30 and crest >= 8.0) else (24.0 if low_r >= 0.20 else 18.0)
            elif sfx_prof == "riser":
                s_spec = (
                    35.0
                    if (swell >= 2.5 and (mid_r >= 0.30 or width >= 0.20))
                    else (26.0 if (mid_r >= 0.25 or width >= 0.18) else 18.0)
                )
            else:
                s_spec = 24.0

            total = max(1, min(99, int(round(s_dur + s_env + s_spec))))
            sfx_label = "whoosh/transition" if is_whoosh else sfx_prof
            reason_en = f"Duration ({dur:.1f}s vs {p_dur:.1f}s) & {sfx_label} transient/spectral envelope fit"
            reason_zh = f"时长（{dur:.1f}s ≈ {p_dur:.1f}s）与 {sfx_label} 瞬态/频谱包络匹配"
            entry = {
                "preset_id": pid,
                "name_zh": name_zh,
                "name_en": name_en,
                "category": cat,
                "similarity": total,
                "bpm": None,
                "mode": "sfx",
                "reason_zh": reason_zh,
                "reason_en": reason_en,
            }
            scored.append((float(total), pid, entry))
            continue

        # ---- Music Preset Similarity (0..100) ----
        p_bpm = int(preset.get("bpm") or 100)
        p_key = str(preset.get("keyscale") or "C major").lower()
        p_mode = str(preset.get("mode_flavor") or "ionian").lower()
        profile = preset.get("expected_profile") or {}
        mix_text = " ".join(str(x).lower() for x in (preset.get("mixing_post") or []))
        style_text = str((preset.get("style") or {}).get("en") or "").lower()

        # 1. BPM proximity (32 pts)
        direct_diff = abs(bpm - p_bpm)
        half_diff = min(abs(bpm - p_bpm * 0.5), abs(bpm - p_bpm * 2.0))
        eff_diff = min(direct_diff, half_diff + 14.0)
        bpm_raw = max(0.0, 1.0 - eff_diff / 48.0)
        bpm_weight = 0.55 + 0.45 * bpm_conf
        s_bpm = 32.0 * (bpm_raw * bpm_weight + 0.65 * (1.0 - bpm_weight))

        # 2. Key / Mode compatibility (16 pts, smoothly softened when key_confidence < 0.70
        #    because extended maj7/min7 chords in CityPop/Jazz blur relative major & minor)
        key_conf = float(mir.get("key_confidence") or 0.5)
        p_is_minor = "minor" in p_key
        same_scale = (key_scale == "minor") == p_is_minor
        conf_blend = max(0.0, min(1.0, (key_conf - 0.35) / 0.40))
        if same_scale:
            s_key = 10.5 + 1.5 * conf_blend
            s_key += (4.0 if p_mode == suggested_mode else 2.0) * (0.55 + 0.45 * conf_blend)
        else:
            s_key = 8.5 - 3.5 * conf_blend

        # 3. Rhythm & Energy alignment (20 pts)
        p_energy = str(profile.get("energy") or "medium").lower()
        p_perc = bool(profile.get("percussive", True))
        rhythm_d = desc["rhythm"]
        if rhythm_d == "ambient":
            s_rhy = 20.0 if (p_energy == "low" and not p_perc) else (15.0 if (p_energy == "low" or not p_perc) else 7.0)
        elif rhythm_d == "driving":
            s_rhy = 20.0 if (p_energy == "high" and p_perc) else (14.0 if (p_energy == "medium" and p_perc) else 7.0)
        else:  # mid-groove
            s_rhy = 19.0 if p_energy == "medium" else (14.0 if p_perc else 10.0)

        # 4. Space / Stereo Width (15 pts)
        p_wide = bool(profile.get("stereo_wide", True))
        space_d = desc["space"]
        if space_d == "dry":
            s_space = 15.0 if (not p_wide or "dry" in mix_text or "intimate" in mix_text) else 8.0
        elif space_d == "wide":
            s_space = 15.0 if (p_wide or "wide" in mix_text or "cathedral" in mix_text or "reverb" in mix_text) else 8.0
        else:
            s_space = 13.0 if p_wide else 11.0

        # 5. Brightness & Dynamics timbre cue (15 pts + arc adjustments)
        bright_d = desc["brightness"]
        dyn_d = desc["dynamics"]
        low_r = float(metrics["low_band_ratio"])
        mid_r = float(metrics["mid_band_ratio"])
        flat = float(metrics["spectral_flatness"])
        cent = float(metrics["spectral_centroid_hz"])
        swell_db = float(metrics["dynamic_swell_db"])
        width = float(metrics["stereo_width"])
        inst_obj = preset.get("instruments") or {}
        inst_text = " ".join(
            str(x).lower()
            for grp in inst_obj.values()
            if isinstance(grp, list)
            for x in grp
        )
        cue_text = f"{pid.lower()} {cat.lower()} {style_text} {mix_text} {inst_text}"
        is_warm_preset = any(
            k in cue_text
            for k in (
                "lo-fi", "lofi", "felt", "acoustic", "tape", "warm", "jazz", "folk",
                "zen", "guofeng", "orchestr", "symphon", "cinematic", "ambient", "organ", "cello",
            )
        )
        is_bright_preset = any(
            k in cue_text
            for k in ("8-bit", "8bit", "chiptune", "pop", "synth", "punk", "rock", "bright", "crisp")
        )
        if bright_d == "warm" or (bright_d == "balanced" and low_r >= 0.60):
            s_timbre = 11.0 if is_warm_preset else 6.0
        elif bright_d == "bright":
            s_timbre = 11.0 if is_bright_preset else 6.5
        else:
            s_timbre = 9.5

        is_orch_cinema = (
            cat == "orchestral-cinema"
            or "orchestr" in cue_text
            or "symphon" in cue_text
            or "cinematic" in cue_text
            or pid == "36-space-ambient-drift"
        )
        is_ambient_other = (not is_orch_cinema) and ("ambient" in cue_text)
        is_chiptune_preset = (
            str(preset.get("ensemble_id") or "") == "nes-2a03-chip"
            or any(k in f"{pid.lower()} {style_text}" for k in ("8bit", "8-bit", "chiptune"))
            or bool(re.search(r"\bnes\b", f"{pid.lower()} {style_text}"))
        )
        is_rock_punk_chip = (
            is_chiptune_preset
            or str(preset.get("ensemble_id") or "") == "snes-16bit-rpg"
            or any(
                k in f"{pid.lower()} {cat.lower()} {style_text}"
                for k in ("rock", "punk", "16bit", "16-bit")
            )
        )

        # Dry, bright, high-flatness (square/sawtooth harmonics + chip noise), driving
        # flat-envelope signature strongly identifies dry console chiptune (e.g., NES 2A03 / VRC6).
        is_dry_chip_profile = _is_dry_chip_signature(mir)

        if dyn_d == "cinematic-swell":
            if is_orch_cinema and (low_r >= 0.60 or cent < 1600.0):
                s_timbre += 12.0
            elif is_orch_cinema:
                s_timbre += 8.0
            elif is_ambient_other and (low_r >= 0.60 or cent < 1600.0):
                s_timbre += 6.0
            if is_rock_punk_chip:
                s_timbre -= 6.0
        elif dyn_d == "compressed" and ("pop" in cat or "game" in cat or "synth" in style_text):
            s_timbre += 4.0
        else:
            s_timbre += 2.5

        if (not is_dry_chip_profile) and is_chiptune_preset and cent < 1800.0:
            s_timbre -= 8.0
        if is_dry_chip_profile:
            pure_mono_chip = _is_pure_mono_chip_signature(mir)
            if is_chiptune_preset:
                s_timbre += 20.0 if pure_mono_chip else 14.0
                if (not p_wide) or ("dry" in mix_text):
                    s_timbre += 4.0
                # For slow/gentle mono chip ballads & pastorales, reward gentle chip presets
                # and penalize high-energy percussive boss-battle chip presets.
                if pure_mono_chip and rhythm_d != "driving":
                    if not p_perc:
                        s_timbre += 12.0
                    elif rhythm_d == "ambient":
                        s_timbre -= 8.0 if p_energy == "high" else 4.0
                    elif p_energy == "high":
                        s_timbre -= 8.0
            elif cat == "game-retro":
                s_timbre += 6.0 if pure_mono_chip else 5.0
            elif is_orch_cinema:
                s_timbre -= 8.0
            elif pure_mono_chip:
                s_timbre -= 6.0
            elif p_wide:
                s_timbre -= 4.0
        elif (
            float(metrics["crest_factor_db"]) >= 17.5
            and float(metrics["onset_density_hz"]) >= 4.5
            and width < 0.14
            and str(preset.get("ensemble_id") or "") == "pop-rock-band"
        ):
            # High-crest, tight-pocket percussive groove (e.g., slap-bass funk / live band)
            s_timbre += 5.0 if ("funk" in cue_text or "slap" in cue_text) else 2.5
        elif (
            mid_r >= 0.45
            and low_r <= 0.54
            and width >= 0.18
            and abs(swell_db) < 1.8
            and rhythm_d != "ambient"
        ):
            # Glossy mid-forward stereo studio groove (DX7 keys, chorus guitar, brass — CityPop / polished pop)
            is_raw_dry_band = ("raw live" in mix_text) or ("dry pocket" in inst_text) or ("funk" in pid.lower())
            if "citypop" in cue_text or "city-pop" in cue_text or "dx7" in cue_text:
                s_timbre += 12.0
            elif str(preset.get("ensemble_id") or "") == "pop-rock-band" and not is_raw_dry_band:
                s_timbre += 4.0
            elif str(preset.get("ensemble_id") or "") == "analog-synth-rig":
                s_timbre -= 4.0

        # Steady loopable arc (minimal swell) + strong mid presence + steady pulse favors
        # game-retro / game-bgm / pop-rock-vocal / lofi-chill over sweeping symphony-orchestra.
        if abs(swell_db) < 1.5 and mid_r >= 0.40 and rhythm_d != "ambient":
            if cat in ("game-retro", "game-bgm", "pop-rock-vocal", "lofi-chill"):
                s_timbre += 5.0
            elif cat == "orchestral-cinema":
                s_timbre -= 5.0

        s_neural, neural_en, neural_zh = _neural_tagger_preset_bonus(preset, tagger_res, mir)
        # Without neural instrument evidence (pure MIR fallback), avoid misclassifying generic Western
        # synth/orchestral tracks into highly specific ethnic/non-standard-scale folk presets.
        if not (tagger_res and tagger_res.get("engine") == "onnx-panns"):
            if (
                str(preset.get("ensemble_id") or "") == "nordic-world-folk"
                or p_mode.startswith(("chinese-", "japanese-", "nordic-", "maqam-"))
            ):
                s_timbre -= 7.0
        total = max(1, min(99, int(round(s_bpm + s_key + s_rhy + s_space + s_timbre + s_neural))))

        reasons_en: list[str] = []
        reasons_zh: list[str] = []
        if direct_diff <= 14:
            reasons_en.append(f"close tempo ({bpm} vs {p_bpm} BPM)")
            reasons_zh.append(f"速度贴近（{bpm} vs {p_bpm} BPM）")
        if same_scale:
            reasons_en.append(f"matching {key_scale} tonality")
            reasons_zh.append(f"{'小调' if key_scale == 'minor' else '大调'}调性一致")
        reasons_en.append(f"{bright_d} timbre & {rhythm_d} feel")
        bright_zh = {"warm": "温暖", "balanced": "均衡", "bright": "明亮"}[bright_d]
        rhythm_zh = {"ambient": "氛围缓流", "mid-groove": "中速律动", "driving": "高能推进"}[rhythm_d]
        reasons_zh.append(f"{bright_zh}音色与{rhythm_zh}织体")
        reasons_en.extend(neural_en)
        reasons_zh.extend(neural_zh)

        entry = {
            "preset_id": pid,
            "name_zh": name_zh,
            "name_en": name_en,
            "category": cat,
            "similarity": total,
            "bpm": p_bpm,
            "mode": p_mode,
            "reason_zh": "；".join(reasons_zh),
            "reason_en": ", ".join(reasons_en),
        }
        scored.append((float(total), pid, entry))

    scored.sort(key=lambda item: (-item[0], item[1]))
    return [item[2] for item in scored[:3]]


def _build_suggested_blocks(
    mir: dict[str, Any],
    top_presets: list[dict[str, Any]],
) -> tuple[list[str], list[dict[str, Any]]]:
    """Select valid modular block IDs (ensemble, mode, mixing) aligned with the MIR profile."""
    block_ids: list[str] = []
    modular_blocks: list[dict[str, Any]] = []
    seen: set[str] = set()

    def _push(kind: str, val: str, label_zh: str, label_en: str, accent: str | None = None) -> None:
        if not val or val in seen:
            return
        seen.add(val)
        block_ids.append(val)
        item: dict[str, Any] = {
            "kind": kind,
            "value": val,
            "labelZh": label_zh,
            "labelEn": label_en,
            "enabled": True,
        }
        if accent:
            item["accent"] = accent
        modular_blocks.append(item)

    top_preset = PRESET_BY_ID.get(top_presets[0]["preset_id"]) if top_presets else None
    ens_id = str((top_preset or {}).get("ensemble_id") or "")
    if ens_id in ENSEMBLE_BY_ID:
        ens = ENSEMBLE_BY_ID[ens_id]
        _push("ensemble", ens_id, ens["name"]["zh-CN"], ens["name"]["en"], accent=ens.get("accent"))

    desc = mir["descriptors"]
    is_sfx = mir["recommended_mode"] == "sfx"

    if is_sfx:
        sfx_mix_1 = (
            "dry close-mic cinema foley recording"
            if desc["space"] == "dry"
            else "cinematic IMAX sub-bass weight and dark hall tail"
        )
        for mx_val in (sfx_mix_1, "zero music melody, pure sound effect design"):
            mx = _MIXING_BY_EN.get(mx_val)
            if mx:
                _push("mixing", mx["en"], mx["zh-CN"], mx["en"])
        return block_ids, modular_blocks

    # Detected mode block
    mode_id = str(mir["suggested_mode"])
    if mode_id in _MODE_BY_ID:
        m = _MODE_BY_ID[mode_id]
        _push("mode", mode_id, m["zh-CN"], m["en"])

    # Space mixing block (avoiding chip-dry + cathedral conflict)
    is_dry_chip_sig = _is_dry_chip_signature(mir)
    if desc["space"] == "dry":
        space_mix = (
            "authentic dry console chip acoustics"
            if (ens_id == "nes-2a03-chip" or is_dry_chip_sig)
            else "close-miked intimate wooden room bloom"
        )
    elif desc["space"] == "wide":
        space_mix = "wide cinematic stereo panorama"
    else:
        space_mix = "lush studio plate reverb"
    if space_mix in _MIXING_BY_EN:
        mx = _MIXING_BY_EN[space_mix]
        _push("mixing", mx["en"], mx["zh-CN"], mx["en"])

    # Brightness mixing block
    tone_mix: str | None = None
    if desc["brightness"] == "warm":
        tone_mix = "warm analog tape saturation"
    elif desc["brightness"] == "bright":
        tone_mix = "crisp punchy modern transient snap"
    if tone_mix and tone_mix in _MIXING_BY_EN:
        mx = _MIXING_BY_EN[tone_mix]
        _push("mixing", mx["en"], mx["zh-CN"], mx["en"])

    # Dynamics mixing block (independent of brightness so warm cinematic-swell tracks keep it)
    if desc["dynamics"] == "cinematic-swell":
        dyn_mix = "natural uncompressed concert dynamic range"
        if dyn_mix in _MIXING_BY_EN:
            mx = _MIXING_BY_EN[dyn_mix]
            _push("mixing", mx["en"], mx["zh-CN"], mx["en"])

    return block_ids, modular_blocks


def _infer_instrument_role(name: str) -> str:
    """Infer the 5-channel arrangement role ('lead'|'harmony'|'bass'|'rhythm'|'texture') for any instrument."""
    low = str(name or "").strip().lower()
    if not low:
        return "lead"
    exact = _PALETTE_ROLE_BY_EN.get(low)
    if exact:
        return exact
    for known, role in _PALETTE_ROLE_BY_EN.items():
        if known in low or low in known:
            return role
    if any(k in low for k in ("bass", "tuba", "808", "reese", "triangle-wave", "contrabass", "sub")):
        return "bass"
    if any(
        k in low
        for k in (
            "vinyl", "crackle", "hiss", "tape", "rain", "wind", "chime", "celesta", "bell",
            "riser", "choir", "halo", "starlight", "ambience", "thunder", "plasma", "noise",
            "dust", "hammer", "handclap", "tambourine", "room air", "foley",
        )
    ):
        return "texture"
    if any(
        k in low
        for k in (
            "drum", "snare", "kick", "hi-hat", "cymbal", "timpani", "taiko", "percussion",
            "shaker", "rim-click", "woodblock", "boom-bap", "brush", "beat", "groove kit",
        )
    ):
        return "rhythm"
    if any(
        k in low
        for k in (
            "pad", "chord", "string ensemble", "strings", "rhythm guitar", "arpeggio", "arps",
            "organ", "harmonium", "harp", "drone", "counterpoint", "koto", "shamisen",
            "accompaniment", "violins", "funk guitar", "chorus guitar",
        )
    ):
        return "harmony"
    return "lead"


def _roles_dict_to_list(roles: dict[str, list[str]]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for role in _VALID_ROLES:
        for item in roles.get(role) or []:
            clean = str(item).strip()
            low = clean.lower()
            if clean and low not in seen:
                seen.add(low)
                out.append({"name": clean, "role": role})
    return out


def _roles_list_to_dict(role_items: list[dict[str, str]]) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = {r: [] for r in _VALID_ROLES}
    seen: set[str] = set()
    for entry in role_items:
        name = str(entry.get("name") or "").strip()
        role = str(entry.get("role") or "").strip().lower()
        if role not in grouped:
            role = _infer_instrument_role(name)
        low = name.lower()
        if name and low not in seen:
            seen.add(low)
            grouped[role].append(name)
    return grouped


def _build_suggested_sections(
    mir: dict[str, Any],
    top_presets: list[dict[str, Any]],
) -> tuple[list[dict[str, str]], str]:
    """Build multi-section dynamic arrangement stages modulated by detected `segment_profile`."""
    if mir["recommended_mode"] == "sfx":
        return [], ""

    desc = mir.get("descriptors") or {}
    rhythm_desc = str(desc.get("rhythm") or "mid-groove")
    seg_prof = mir.get("segment_profile") or {}
    has_breakdown = bool(seg_prof.get("has_breakdown", False))
    breakdown_pos = float(seg_prof.get("breakdown_position") or 0.62)
    breakdown_pos = max(0.25, min(0.82, breakdown_pos))
    arc_shape = str(seg_prof.get("arc_shape") or "steady")

    top_preset = PRESET_BY_ID.get(top_presets[0]["preset_id"]) if top_presets else None
    raw_secs = (top_preset or {}).get("sections") or []
    sections: list[dict[str, str]] = []
    for sec in raw_secs:
        tag = str(sec.get("tag") or "").strip()
        cue = str(sec.get("cue") or "").strip()
        if not tag:
            continue
        sections.append({"tag": tag, "cue": cue, "lyrics": ""})

    breakdown_cue = (
        "stripped back to intimate solo reflection and sustained pedal before gentle return"
        if rhythm_desc == "ambient"
        else "drums drop back into stripped-back intimate breakdown and solo spotlight before building back to climax"
    )

    if not sections:
        if rhythm_desc == "ambient":
            if arc_shape == "gradual-build":
                sections = [
                    {"tag": "Intro", "cue": "whisper-quiet sparse motif entering gently in open space", "lyrics": ""},
                    {"tag": "Theme A", "cue": "warm harmonic layer unfolding gradually, drumless breathing flow", "lyrics": ""},
                    {"tag": "Rising Build", "cue": "swelling counter-melody and shimmering upper layers building intensity", "lyrics": ""},
                    {"tag": "Climax Swell", "cue": "full warm harmonic bloom at peak dynamic depth", "lyrics": ""},
                    {"tag": "Outro", "cue": "unhurried decrescendo fading cleanly into tranquil room tail", "lyrics": ""},
                ]
            elif arc_shape == "explosive":
                sections = [
                    {"tag": "Intro", "cue": "hushed atmospheric suspension holding minimalist tension", "lyrics": ""},
                    {"tag": "Surge Peak", "cue": "sudden high-contrast full harmonic swell with deep sub warmth", "lyrics": ""},
                    {"tag": "Bridge", "cue": breakdown_cue, "lyrics": ""},
                    {"tag": "Final Bloom", "cue": "expansive resonant reprise with shimmering upper texture", "lyrics": ""},
                    {"tag": "Outro", "cue": "clean lingering decay into silence", "lyrics": ""},
                ]
            else:
                sections = [
                    {"tag": "Intro", "cue": "sparse delicate motif entering gently in open space", "lyrics": ""},
                    {"tag": "Theme A", "cue": "warm harmonic layer unfolding slowly, drumless breathing flow", "lyrics": ""},
                    {"tag": "Development", "cue": "subtle counter-melody and shimmering upper texture entering", "lyrics": ""},
                    {"tag": "Bridge", "cue": breakdown_cue, "lyrics": ""},
                    {"tag": "Reprise", "cue": "full warm harmonic bloom with expressive dynamic swell", "lyrics": ""},
                    {"tag": "Outro", "cue": "gradual decrescendo fading cleanly into tranquil room tail", "lyrics": ""},
                ]
        elif arc_shape == "gradual-build":
            sections = [
                {"tag": "Intro", "cue": "sparse quiet lead motif pickup with soft minimal pulse", "lyrics": ""},
                {"tag": "Theme A", "cue": "restrained groove entering steadily as bass and harmony layer in", "lyrics": ""},
                {"tag": "Rising Build", "cue": "gradually intensifying arrangement with rising harmonic tension and fuller percussion", "lyrics": ""},
                {"tag": "Bridge", "cue": breakdown_cue if has_breakdown else "brief expressive breath and harmonic turn before peak", "lyrics": ""},
                {"tag": "Grand Climax", "cue": "full-band soaring climax at maximum layered energy and dynamic lift", "lyrics": ""},
                {"tag": "Outro", "cue": "clean resolving turnaround tapering smoothly", "lyrics": ""},
            ]
        elif arc_shape == "explosive":
            sections = [
                {"tag": "Intro", "cue": "quiet hushed atmospheric opening setting stark dynamic contrast", "lyrics": ""},
                {"tag": "Build-Up", "cue": "rapid accelerating rhythmic fill and ascending harmonic tension", "lyrics": ""},
                {"tag": "Explosive Peak", "cue": "sudden high-contrast full-band impact with punchy bass and driving hook", "lyrics": ""},
                {"tag": "Bridge", "cue": breakdown_cue, "lyrics": ""},
                {"tag": "Final Surge", "cue": "maximum high-impact full arrangement finale with sparkling accents", "lyrics": ""},
                {"tag": "Outro", "cue": "tight crisp cutoff ending cleanly", "lyrics": ""},
            ]
        elif arc_shape == "steady" and not has_breakdown:
            sections = [
                {"tag": "Intro", "cue": "crisp lead hook pickup locking straight into the steady groove", "lyrics": ""},
                {"tag": "Theme A", "cue": "tight consistent groove pocket with clear melodic lead and bass", "lyrics": ""},
                {"tag": "Theme B", "cue": "complementary counter-melody and harmonic lift keeping steady momentum", "lyrics": ""},
                {"tag": "Variation", "cue": "tasteful rhythmic and textural shift adding fresh upper sparkle", "lyrics": ""},
                {"tag": "Reprise", "cue": "cohesive full-groove return of primary hook", "lyrics": ""},
                {"tag": "Outro", "cue": "clean turnaround cadence ready to resolve smoothly", "lyrics": ""},
            ]
        else:
            sections = [
                {"tag": "Intro", "cue": "light airy lead motif pickup with minimal rhythm", "lyrics": ""},
                {"tag": "Verse 1", "cue": "intimate restrained groove, sparse accompaniment leaving clear melodic space", "lyrics": ""},
                {"tag": "Pre-Chorus", "cue": "rising harmonic tension and crisp percussion fill building lift", "lyrics": ""},
                {"tag": "Chorus 1", "cue": "full-band arrival with rich harmony layers, punchy bass, and soaring hook", "lyrics": ""},
                {"tag": "Bridge", "cue": breakdown_cue, "lyrics": ""},
                {"tag": "Final Chorus", "cue": "triumphant full arrangement peak with counter-melody and rhythmic sparkle", "lyrics": ""},
                {"tag": "Outro", "cue": "crisp melodic turnaround fading cleanly", "lyrics": ""},
            ]

    # Modulate preset or generic sections with real detected breakdown / dynamic arc
    if has_breakdown and sections:
        bd_idx = next(
            (
                idx
                for idx, s in enumerate(sections)
                if any(k in s["tag"].lower() for k in ("bridge", "breakdown", "solo", "break", "interlude"))
            ),
            -1,
        )
        if bd_idx < 0:
            insert_at = max(1, min(len(sections) - 1, int(round(breakdown_pos * len(sections)))))
            sections.insert(insert_at, {"tag": "Bridge", "cue": breakdown_cue, "lyrics": ""})
        else:
            existing_cue = sections[bd_idx]["cue"].lower()
            if not any(k in existing_cue for k in ("drop", "strip", "quiet", "solo", "breakdown", "half-time")):
                prefix = "stripped back quietly, " if rhythm_desc == "ambient" else "drums drop back, "
                sections[bd_idx]["cue"] = f"{prefix}{sections[bd_idx]['cue']}".strip(", ")
    elif arc_shape == "gradual-build" and len(sections) >= 3:
        if "sparse" not in sections[0]["cue"].lower() and "quiet" not in sections[0]["cue"].lower():
            sections[0]["cue"] = f"sparse gentle build-in, {sections[0]['cue']}".strip(", ")
    elif arc_shape == "explosive" and len(sections) >= 4:
        peak_idx = max(1, len(sections) - 2)
        if "contrast" not in sections[peak_idx]["cue"].lower() and "explosive" not in sections[peak_idx]["cue"].lower():
            sections[peak_idx]["cue"] = f"high-contrast dynamic surge, {sections[peak_idx]['cue']}".strip(", ")

    blocks = [f"[{s['tag']} - {s['cue']}]" if s["cue"] else f"[{s['tag']}]" for s in sections]
    return sections, "\n\n".join(blocks)


def _extract_preset_instruments(
    top_preset: dict[str, Any] | None,
    rhythm_desc: str,
) -> tuple[dict[str, list[str]], list[str]]:
    """Preserve full multi-instrument lineup (lead, harmony, bass, rhythm, texture) without [:1] truncation."""
    inst = (top_preset or {}).get("instruments") or {}
    lead = [str(x).strip() for x in (inst.get("lead") or []) if str(x).strip()][:3]
    harmony = [str(x).strip() for x in (inst.get("harmony") or []) if str(x).strip()][:3]
    bass = [str(x).strip() for x in (inst.get("bass") or []) if str(x).strip()][:2]
    rhythm = (
        []
        if rhythm_desc == "ambient"
        else [str(x).strip() for x in (inst.get("rhythm") or []) if str(x).strip()][:2]
    )
    texture = [str(x).strip() for x in (inst.get("texture") or []) if str(x).strip()][:2]

    roles = {
        "lead": lead,
        "harmony": harmony,
        "bass": bass,
        "rhythm": rhythm,
        "texture": texture,
    }
    flat: list[str] = []
    seen: set[str] = set()
    for grp in (lead, harmony, bass, rhythm, texture):
        for item in grp:
            low = item.lower()
            if low not in seen:
                seen.add(low)
                flat.append(item)
    return roles, flat


def _merge_neural_instruments_into_roles(
    roles: dict[str, list[str]],
    tagger_res: dict[str, Any] | None,
    rhythm_desc: str,
) -> tuple[dict[str, list[str]], list[str]]:
    """Weave verified neural CPU ONNX-detected instruments directly into the 5-channel lineup."""
    merged: dict[str, list[str]] = {r: list(roles.get(r) or []) for r in _VALID_ROLES}
    if tagger_res and tagger_res.get("engine") == "onnx-panns":
        generic_skip = {"plucked string instrument", "studio percussion", "percussive drums", "symphony orchestra"}
        existing_blob = " ".join(x.lower() for grp in merged.values() for x in grp)
        role_caps = {"lead": 4, "harmony": 4, "bass": 2, "rhythm": 2, "texture": 2}
        # Map canonical family keywords so we don't duplicate an instrument already richly named by preset
        family_keywords: dict[str, tuple[str, ...]] = {
            "guitar": ("guitar",),
            "bass": ("bass", "808", "reese"),
            "piano": ("piano", "dx7", "rhodes", "clavinet", "organ", "keyboard", "harpsichord"),
            "synth": ("synth", "pad", "juno", "moog", "arpeggio", "chip", "square-wave"),
            "drums": ("drum", "snare", "kick", "hi-hat", "timpani", "taiko", "percussion", "brush"),
            "brass": ("brass", "horn", "trumpet", "trombone"),
            "sax": ("sax", "saxophone"),
            "strings": ("string", "violin", "cello", "viola", "orchestra"),
            "woodwind": ("flute", "dizi", "shakuhachi", "clarinet", "oboe", "harmonica"),
            "plucked-folk": ("guzheng", "zither", "harp", "koto", "shamisen", "banjo", "ukulele", "mandolin", "sitar"),
            "mallet": ("marimba", "vibraphone", "glockenspiel", "celesta", "xylophone"),
        }
        is_guofeng_lineup = any(k in existing_blob for k in ("guzheng", "dizi", "erhu", "shakuhachi", "koto"))
        is_chip_lineup = any(k in existing_blob for k in ("8-bit", "square-wave", "chiptune", "pulse-wave"))
        for item in tagger_res.get("tags") or []:
            src = str(item.get("source") or "onnx").lower()
            if src != "onnx":
                continue
            nm = str(item.get("name") or "").strip()
            conf = float(item.get("confidence") or 0.0)
            role = str(item.get("role") or "").strip().lower()
            fam = str(item.get("family") or "").strip().lower()
            if not nm or conf < 0.055 or nm.lower() in generic_skip:
                continue
            # Suppress subtle harmonic guitar bleed on pure Guofeng plucked-zither or 8-bit square-wave tracks
            if fam == "guitar" and conf < 0.22 and (is_guofeng_lineup or is_chip_lineup):
                continue
            if role not in _VALID_ROLES:
                role = _infer_instrument_role(nm)
            if rhythm_desc == "ambient" and (role == "rhythm" or fam == "drums"):
                continue
            kws = family_keywords.get(fam, (nm.lower(),))
            if any(kw in existing_blob for kw in kws):
                continue
            if len(merged[role]) < role_caps[role]:
                # High-confidence neural instrument goes first in its role slot
                if conf >= 0.14:
                    merged[role].insert(0, nm)
                else:
                    merged[role].append(nm)
                existing_blob = f"{existing_blob} {nm.lower()}"

    flat: list[str] = []
    seen: set[str] = set()
    for role in _VALID_ROLES:
        for item in merged[role]:
            low = item.lower()
            if low not in seen:
                seen.add(low)
                flat.append(item)
    return merged, flat


def _resolve_vocal_prompt_phrases(vocal_info: dict[str, Any] | None) -> tuple[str, str]:
    """Return bilingual vocal or instrumental prompt phrases from vocal detection metadata."""
    info = vocal_info if isinstance(vocal_info, dict) else {}
    if not bool(info.get("has_vocals")):
        return "instrumental", "纯音乐（无人声）"
    profile = info.get("profile") if isinstance(info.get("profile"), dict) else None
    en = str((profile or {}).get("prompt_en") or "").strip() or "expressive vocal performance"
    zh = str((profile or {}).get("prompt_zh") or "").strip() or "含人声演唱"
    return en, zh


def _synthesize_mir_prompts(
    mir: dict[str, Any],
    top_presets: list[dict[str, Any]],
    tagger_res: dict[str, Any] | None = None,
) -> tuple[str, str, list[str]]:
    """Build clean, ACE-Music-V1-Flash-compliant English & Chinese prompts preserving full instrument diversity."""
    top_preset = PRESET_BY_ID.get(top_presets[0]["preset_id"]) if top_presets else None
    desc = mir["descriptors"]

    bright_en = {
        "warm": "warm rounded low-mid tone",
        "balanced": "balanced full-spectrum tone",
        "bright": "crisp bright upper-harmonic presence",
    }[desc["brightness"]]
    bright_zh = {"warm": "温暖圆润中低频音色", "balanced": "均衡全频段音色", "bright": "明亮清脆高频质感"}[desc["brightness"]]

    rhythm_en = {
        "ambient": "spacious unhurried ambient flow",
        "mid-groove": "steady organic mid-tempo groove",
        "driving": "energetic driving rhythmic pulse",
    }[desc["rhythm"]]
    rhythm_zh = {"ambient": "舒缓流动的氛围铺陈", "mid-groove": "稳定自然的中速律动", "driving": "紧凑推进的高能节奏"}[desc["rhythm"]]

    top_ens_id = str((top_preset or {}).get("ensemble_id") or "")
    is_dry_chip_prompt = top_ens_id == "nes-2a03-chip" or _is_dry_chip_signature(mir)
    space_en = {
        "dry": "authentic dry console chip acoustics" if is_dry_chip_prompt else "close-miked intimate dry studio space",
        "studio": "polished balanced studio room reverb",
        "wide": "wide stereo cinematic hall panorama",
    }[desc["space"]]
    space_zh = {
        "dry": "纯正干爽复古芯片直出" if is_dry_chip_prompt else "近场贴耳干爽空间",
        "studio": "精致均衡录音室混响",
        "wide": "宽阔立体声场大厅空间",
    }[desc["space"]]

    dyn_en = {
        "compressed": "tight punchy modern mastered dynamics",
        "expressive": "expressive natural musical dynamics",
        "cinematic-swell": "gradually swelling cinematic dynamic arc",
    }[desc["dynamics"]]
    dyn_zh = {"compressed": "紧致饱满的现代压缩动态", "expressive": "富有呼吸感的自然动态起伏", "cinematic-swell": "由弱渐强的电影级动态推升"}[desc["dynamics"]]

    style_en = str(((top_preset or {}).get("style") or {}).get("en") or "Modern studio arrangement").strip()
    style_zh = str(((top_preset or {}).get("style") or {}).get("zh-CN") or "现代录音室编曲").strip()

    if mir["recommended_mode"] == "sfx":
        dur = float(mir["duration_seconds"])
        prompt_en = (
            f"{style_en}, crafted around a {dur:.1f}-second profile with {bright_en}, "
            f"{space_en}, and {dyn_en}. Sound effect only, no musical melody or rhythm loop."
        )
        prompt_zh = (
            f"{style_zh}，约 {dur:.1f} 秒短音效轮廓，呈现{bright_zh}、{space_zh}与{dyn_zh}；"
            "纯影视音效设计（无背景旋律与循环鼓点）。"
        )
        return prompt_en, prompt_zh, []

    roles, _preset_flat = _extract_preset_instruments(top_preset, desc["rhythm"])
    roles, flat_instruments = _merge_neural_instruments_into_roles(roles, tagger_res, desc["rhythm"])
    lead = roles["lead"]
    harmony = roles["harmony"]
    bass = roles["bass"]
    rhythm = roles["rhythm"]
    texture = roles["texture"]

    inst_bits: list[str] = []
    if lead:
        inst_bits.append(f"led by {', '.join(lead)}")
    if harmony:
        inst_bits.append(f"layered with {', '.join(harmony)}")
    if bass:
        inst_bits.append(f"anchored by {', '.join(bass)}")
    if rhythm:
        inst_bits.append(f"with {', '.join(rhythm)}")
    elif desc["rhythm"] == "ambient":
        inst_bits.append("drumless, no drums, no percussion")
    if texture:
        inst_bits.append(f"textured with {', '.join(texture)}")
    inst_clause = ", ".join(inst_bits)

    arc_en = str(((top_preset or {}).get("dynamic_arc") or {}).get("en") or "").strip()
    arc_zh = str(((top_preset or {}).get("dynamic_arc") or {}).get("zh-CN") or "").strip()

    neural_moods = (tagger_res or {}).get("moods") or []
    mood_clause_en = (
        f"conveying {neural_moods[0]['name']} mood"
        if neural_moods and float(neural_moods[0].get("confidence") or 0.0) >= 0.08
        else ""
    )
    mood_clause_zh = (
        f"情绪偏向{neural_moods[0]['name_zh']}；"
        if neural_moods and float(neural_moods[0].get("confidence") or 0.0) >= 0.08
        else ""
    )
    vocal_en, vocal_zh_text = _resolve_vocal_prompt_phrases((tagger_res or {}).get("vocals"))

    mode_entry = _MODE_BY_ID.get(str(mir["suggested_mode"]))
    mode_en = mode_entry["en"] if mode_entry else f"{mir['key_scale']} tonality"
    mode_zh = mode_entry["zh-CN"] if mode_entry else mir["key_label"]
    modal_prof = mir.get("modal_profile") if isinstance(mir.get("modal_profile"), dict) else {}
    hybrid_traits = modal_prof.get("hybrid_traits") if isinstance(modal_prof.get("hybrid_traits"), list) else []
    if hybrid_traits:
        trait_en = ", ".join(str(t.get("en") or "").strip() for t in hybrid_traits if isinstance(t, dict) and t.get("en"))
        trait_zh = "、".join(str(t.get("zh-CN") or "").strip() for t in hybrid_traits if isinstance(t, dict) and t.get("zh-CN"))
        if trait_en:
            mode_en = f"{mode_en} {trait_en}"
        if trait_zh:
            mode_zh = f"{mode_zh}，{trait_zh}"

    bpm = int(mir["bpm"])
    key_label = str(mir["key_label"])

    parts_en = [
        f"{style_en} at around {bpm} BPM in {key_label} ({mode_en})",
        inst_clause,
        mood_clause_en,
        arc_en,
        f"{rhythm_en}, {bright_en}",
        f"production featuring {space_en} and {dyn_en}",
        vocal_en,
    ]
    prompt_en = ". ".join(p.rstrip(". ") for p in parts_en if p) + "."

    inst_zh_preview = "、".join(flat_instruments[:7])
    prompt_zh = (
        f"{style_zh}；速度约 {bpm} BPM，调性 {key_label}（{mode_zh}）；"
        + (f"核心配器：{inst_zh_preview}；" if inst_zh_preview else "")
        + mood_clause_zh
        + (f"动态演进：{arc_zh}；" if arc_zh else "")
        + f"织体呈现{rhythm_zh}与{bright_zh}；"
        f"混音采用{space_zh}及{dyn_zh}；"
        + f"{vocal_zh_text.rstrip('。 ')}。"
    )
    return prompt_en, prompt_zh, flat_instruments


def _prepare_multimodal_audio_snippet(
    audio_path: Path,
    max_seconds: float = MAX_MULTIMODAL_SNIPPET_SECONDS,
) -> tuple[str, str]:
    """Encode up to `max_seconds` and `MAX_MULTIMODAL_SNIPPET_BYTES` of reference audio to base64."""
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        try:
            with tempfile.TemporaryDirectory(prefix="ace-mm-snip-") as tmpdir:
                out_mp3 = Path(tmpdir) / "snippet.mp3"
                proc = subprocess.run(
                    [
                        ffmpeg,
                        "-y",
                        "-v", "error",
                        "-i", str(audio_path),
                        "-t", f"{max_seconds:.1f}",
                        "-ac", "1",
                        "-ar", "22050",
                        "-codec:a", "libmp3lame",
                        "-b:a", "96k",
                        str(out_mp3),
                    ],
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    timeout=25,
                    **windows_no_window_kwargs(force=True),
                )
                if (
                    proc.returncode == 0
                    and out_mp3.is_file()
                    and 128 < out_mp3.stat().st_size <= MAX_MULTIMODAL_SNIPPET_BYTES
                ):
                    return base64.b64encode(out_mp3.read_bytes()).decode("ascii"), "mp3"

                # Fallback when libmp3lame is unavailable: compact 16 kHz mono WAV (<= ~800 KB for 25s)
                out_wav = Path(tmpdir) / "snippet.wav"
                proc_wav = subprocess.run(
                    [
                        ffmpeg,
                        "-y",
                        "-v", "error",
                        "-i", str(audio_path),
                        "-t", f"{max_seconds:.1f}",
                        "-ac", "1",
                        "-ar", "16000",
                        "-f", "wav",
                        str(out_wav),
                    ],
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    timeout=25,
                    **windows_no_window_kwargs(force=True),
                )
                if (
                    proc_wav.returncode == 0
                    and out_wav.is_file()
                    and 128 < out_wav.stat().st_size <= MAX_MULTIMODAL_SNIPPET_BYTES
                ):
                    return base64.b64encode(out_wav.read_bytes()).decode("ascii"), "wav"
        except Exception:
            pass

    if audio_path.suffix.lower() == ".wav":
        with wave.open(str(audio_path), "rb") as wf:
            params = wf.getparams()
            frame_bytes = max(1, params.nchannels * params.sampwidth)
            max_byte_frames = max(1, (MAX_MULTIMODAL_SNIPPET_BYTES - 44) // frame_bytes)
            max_frames = min(
                wf.getnframes(),
                int(round(wf.getframerate() * max_seconds)),
                max_byte_frames,
            )
            frames = wf.readframes(max_frames)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as out_wf:
            out_wf.setnchannels(params.nchannels)
            out_wf.setsampwidth(params.sampwidth)
            out_wf.setframerate(params.framerate)
            out_wf.writeframes(frames)
        return base64.b64encode(buf.getvalue()).decode("ascii"), "wav"

    ext = audio_path.suffix.lower().lstrip(".")
    if ext not in ("mp3", "wav"):
        raise RuntimeError(
            f"ffmpeg is required to prepare multimodal audio snippet for '.{ext or 'unknown'}' files."
        )
    with audio_path.open("rb") as fh:
        raw = fh.read(MAX_MULTIMODAL_SNIPPET_BYTES)
    return base64.b64encode(raw).decode("ascii"), ext


def _strip_json_fence(text: str) -> str:
    s = text.strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.IGNORECASE)
        s = re.sub(r"\s*```$", "", s)
    return s.strip()


def _extract_json_object_text(text: str) -> str:
    """Extract a JSON object payload from raw text, fenced markdown, or mixed CLI output."""
    cleaned = _strip_json_fence(text)
    if cleaned.startswith("{") and cleaned.endswith("}"):
        return cleaned
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.IGNORECASE | re.DOTALL)
    if fence_match:
        return fence_match.group(1).strip()
    first = cleaned.find("{")
    last = cleaned.rfind("}")
    if first != -1 and last > first:
        return cleaned[first : last + 1].strip()
    return cleaned


def _parse_structured_llm_content(content: str) -> dict[str, Any]:
    """Parse structured JSON or plain-text style-reverse response into normalized fields."""
    cleaned = _extract_json_object_text(content)
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            mm_inst: list[str] = []
            mm_inst_roles: list[dict[str, str]] = []
            raw_inst = parsed.get("instruments")
            if isinstance(raw_inst, list):
                for x in raw_inst:
                    s = str(x).strip()
                    if s and s.lower() not in {i.lower() for i in mm_inst}:
                        mm_inst.append(s)
                        mm_inst_roles.append({"name": s, "role": _infer_instrument_role(s)})
                mm_inst = mm_inst[:12]
                mm_inst_roles = mm_inst_roles[:12]
            elif isinstance(raw_inst, dict):
                for role_key, grp in raw_inst.items():
                    norm_role = str(role_key).strip().lower()
                    if isinstance(grp, list):
                        for x in grp:
                            s = str(x).strip()
                            if s and s.lower() not in {i.lower() for i in mm_inst}:
                                mm_inst.append(s)
                                eff_role = norm_role if norm_role in _VALID_ROLES else _infer_instrument_role(s)
                                mm_inst_roles.append({"name": s, "role": eff_role})
                mm_inst = mm_inst[:12]
                mm_inst_roles = mm_inst_roles[:12]

            mm_secs: list[dict[str, str]] = []
            raw_secs = parsed.get("sections")
            if isinstance(raw_secs, list):
                for item in raw_secs[:10]:
                    if isinstance(item, dict):
                        tag = str(item.get("tag") or "").strip()
                        cue = str(item.get("cue") or "").strip()
                        if tag:
                            mm_secs.append({"tag": tag, "cue": cue, "lyrics": ""})

            return {
                "prompt_en": str(parsed.get("prompt_en") or "").strip(),
                "prompt_zh": str(parsed.get("prompt_zh") or "").strip(),
                "caption": str(parsed.get("caption") or parsed.get("prompt_en") or cleaned).strip(),
                "instruments": mm_inst,
                "instrument_roles": mm_inst_roles,
                "sections": mm_secs,
            }
    except json.JSONDecodeError:
        pass

    return {
        "prompt_en": "",
        "prompt_zh": "",
        "caption": content.strip(),
        "instruments": [],
        "instrument_roles": [],
        "sections": [],
    }


def _extract_chat_content(resp_obj: dict[str, Any]) -> str:
    choices = resp_obj.get("choices") or []
    if not choices or not isinstance(choices[0], dict):
        return ""
    msg = choices[0].get("message") or {}
    content = msg.get("content")
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for part in content:
            if isinstance(part, dict) and part.get("type") == "text" and part.get("text"):
                parts.append(str(part["text"]))
        return "\n".join(parts).strip()
    return ""


def _should_invoke_multimodal(cfg: dict[str, Any] | None) -> bool:
    if not isinstance(cfg, dict):
        return False
    enabled_flag = cfg.get("enabled")
    if enabled_flag is False:
        return False
    if not enabled_flag and str(cfg.get("provider") or "").strip().lower() != "openai-compatible":
        return False
    api_base = str(cfg.get("api_base") or "").strip()
    model = str(cfg.get("model") or "").strip()
    return bool(api_base and model)


def _validate_multimodal_url(url: str) -> urllib.parse.ParseResult:
    """Validate that a multimodal API URL uses http:// or https:// with a non-empty hostname."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        raise ValueError(
            "Invalid multimodal api_base: only http:// and https:// URLs with a hostname are allowed"
        )
    return parsed


class _SafeHttpRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Reject HTTP redirects targeting non-http/https schemes or hostless URLs."""

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> urllib.request.Request | None:
        _validate_multimodal_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_LOCAL_AI_CLI_SPECS: tuple[tuple[str, bool, str], ...] = (
    ("agy", True, "Antigravity CLI (agy)"),
    ("claude", False, "Claude Code CLI (claude)"),
    ("codex", False, "OpenAI Codex CLI (codex)"),
)


def _find_cli_binary(cli_id: str) -> str | None:
    """Locate a local AI CLI executable on PATH or standard user install locations."""
    found = shutil.which(cli_id)
    if found:
        return str(Path(found).expanduser().resolve())

    home = Path.home()
    is_win = sys.platform == "win32"
    search_dirs: list[Path] = [
        home / ".local" / "bin",
        home / ".gemini" / "antigravity-cli" / "bin",
        home / ".npm-global" / "bin",
    ]
    if is_win:
        search_dirs.extend([
            home / "AppData" / "Roaming" / "npm",
            home / "AppData" / "Local" / "Programs",
        ])

    names = (f"{cli_id}.exe", f"{cli_id}.cmd", f"{cli_id}.bat", cli_id) if is_win else (cli_id,)
    for directory in search_dirs:
        if not directory.is_dir():
            continue
        for name in names:
            cand = directory / name
            try:
                if cand.is_file() and (is_win or os.access(cand, os.X_OK)):
                    return str(cand.resolve())
            except OSError:
                continue
        if is_win and directory.name.lower() == "programs":
            sub = directory / cli_id
            if sub.is_dir():
                for name in names:
                    cand = sub / name
                    try:
                        if cand.is_file():
                            return str(cand.resolve())
                    except OSError:
                        continue
    return None


def detect_local_ai_clis() -> dict[str, Any]:
    """Auto-detect installed local AI CLIs in priority order (`agy` > `claude` > `codex`)."""
    available: list[dict[str, Any]] = []
    seen_paths: set[str] = set()
    is_win = sys.platform == "win32"

    for cli_id, native_audio, label in _LOCAL_AI_CLI_SPECS:
        binary = _find_cli_binary(cli_id)
        if not binary:
            continue
        norm_key = binary.lower() if is_win else binary
        if norm_key in seen_paths:
            continue
        seen_paths.add(norm_key)
        available.append({
            "id": cli_id,
            "binary": binary,
            "native_audio": native_audio,
            "label": label,
        })

    return {
        "available": available,
        "preferred": available[0]["id"] if available else None,
        "checked": [spec[0] for spec in _LOCAL_AI_CLI_SPECS],
    }


def _format_audio_anchor_context(
    mir: dict[str, Any],
    tagger_result: dict[str, Any] | None = None,
) -> str:
    """Format shared ONNX (genres/instruments/vocals) + MIR modal/spectral anchors for CLI & LLM prompts."""
    lines: list[str] = []
    modal_prof = mir.get("modal_profile") if isinstance(mir.get("modal_profile"), dict) else None
    spec_prof = mir.get("spectral_profile") if isinstance(mir.get("spectral_profile"), dict) else None
    if modal_prof:
        traits = ", ".join(
            str(t.get("en") or "") for t in (modal_prof.get("hybrid_traits") or []) if isinstance(t, dict) and t.get("en")
        )
        chars = ", ".join(str(x) for x in (modal_prof.get("characteristic_intervals") or []))
        lines.append(
            f"- Modal/Scale Fit: primary={modal_prof.get('primary_mode')} "
            f"(in_scale={modal_prof.get('in_scale_pct')}%, lift=+{modal_prof.get('lift_pct')}%), "
            f"secondary={modal_prof.get('secondary_mode')} (lift=+{modal_prof.get('secondary_lift_pct')}%), "
            f"characteristic_intervals=[{chars or 'none'}], hybrid_traits=[{traits or 'none'}]"
        )
    if spec_prof:
        lines.append(
            f"- Spectral Profile: balance={spec_prof.get('balance_label')} "
            f"(low={spec_prof.get('low_pct')}%/mid={spec_prof.get('mid_pct')}%/high={spec_prof.get('high_pct')}%), "
            f"mono_hardware={spec_prof.get('mono_hardware')}, "
            f"note_density={spec_prof.get('note_density_label')} ({spec_prof.get('onset_density_hz')}Hz)"
        )
    tr = tagger_result if isinstance(tagger_result, dict) else {}
    tags = tr.get("tags") or []
    tag_lines = ", ".join(
        f"{t.get('name')} ({t.get('role')}, conf={t.get('confidence')})"
        for t in tags[:8]
        if isinstance(t, dict) and t.get("name")
    )
    genres = tr.get("genres") or []
    genre_lines = ", ".join(
        f"{g.get('key') or g.get('name')} ({round(float(g.get('confidence') or 0.0), 2)})"
        for g in genres[:5]
        if isinstance(g, dict) and (g.get("key") or g.get("name"))
    )
    vocals = tr.get("vocals") if isinstance(tr.get("vocals"), dict) else {}
    if vocals.get("has_vocals"):
        vp = vocals.get("profile") if isinstance(vocals.get("profile"), dict) else {}
        vocal_str = (
            f"present (conf={round(float(vocals.get('confidence') or 0.0), 2)}, "
            f"ensemble={vp.get('ensemble')}, delivery={vp.get('delivery')}, space={vp.get('space')})"
        )
    else:
        vocal_str = "instrumental / none"
    engine_lbl = str(tr.get("engine") or "builtin-acoustic")
    lines.append(f"- CPU ONNX Tagger ({engine_lbl}) genres: {genre_lines or 'none'}")
    lines.append(f"- CPU ONNX Tagger ({engine_lbl}) instruments: {tag_lines or 'none'}")
    lines.append(f"- CPU ONNX Tagger ({engine_lbl}) vocals: {vocal_str}")
    return "\n".join(lines) + "\n"


def _build_local_cli_prompts(
    audio_path: Path,
    mir: dict[str, Any],
    tagger_result: dict[str, Any],
) -> tuple[str, str]:
    """Construct (agy_native_audio_prompt, text_only_cli_prompt) with MIR + Tier-3 anchors."""
    desc = mir.get("descriptors") or {}
    seg_prof = mir.get("segment_profile") or {}
    curve = mir.get("energy_curve") or []
    metrics = mir.get("metrics") or {}
    anchor_block = _format_audio_anchor_context(mir, tagger_result)

    mir_summary = (
        f"Layer 1 MIR + Mandatory CPU ONNX Ground-Truth Anchors (TRUST BPM, KEY & ONNX facts):\n"
        f"- File: {audio_path.name} (duration={mir.get('duration_seconds')}s)\n"
        f"- BPM: {mir.get('bpm')} (confidence={mir.get('bpm_confidence')})\n"
        f"- Key: {mir.get('key_label')} (mode={mir.get('suggested_mode')}, confidence={mir.get('key_confidence')})\n"
        f"- Descriptors: brightness={desc.get('brightness')}, rhythm={desc.get('rhythm')}, "
        f"space={desc.get('space')}, dynamics={desc.get('dynamics')}\n"
        f"{anchor_block}"
        f"- Spectral metrics: centroid={metrics.get('spectral_centroid_hz')}Hz, "
        f"flatness={metrics.get('spectral_flatness')}, "
        f"bands(low/mid/high)={metrics.get('low_band_ratio')}/{metrics.get('mid_band_ratio')}/{metrics.get('high_band_ratio')}, "
        f"onset_density={metrics.get('onset_density_hz')}Hz, stereo_width={metrics.get('stereo_width')}, "
        f"crest={metrics.get('crest_factor_db')}dB, swell={metrics.get('dynamic_swell_db')}dB\n"
        f"- Temporal energy_curve (0..1): {curve}\n"
        f"- Segment profile: arc_shape={seg_prof.get('arc_shape')}, "
        f"has_breakdown={seg_prof.get('has_breakdown')}, "
        f"breakdown_position={seg_prof.get('breakdown_position')}, "
        f"dynamic_contrast_db={seg_prof.get('dynamic_contrast_db')}\n"
    )

    schema_contract = (
        'Return ONLY raw JSON (no markdown commentary outside the JSON object) with exact keys:\n'
        '{"prompt_en": "...", "prompt_zh": "...", "caption": "...", '
        '"instruments": ["instrument 1", "instrument 2", ...], '
        '"sections": [{"tag": "Intro", "cue": "..."}, {"tag": "Verse 1", "cue": "..."}, ...]}.'
    )

    agy_prompt = (
        f"Listen directly to the reference audio file at {str(audio_path)} by calling your `read_file` tool "
        f'with `AudioOptions: {{"StartTime": 0, "EndTime": 35000}}` on Path="{str(audio_path)}".\n'
        "You are a senior music producer reversing this reference track into an ACE-Music-V1-Flash studio prompt.\n"
        "Trust the Layer 1 MIR BPM and Key anchors below, identify every audible instrument, era, production craft, "
        "and section-by-section dynamic contrast (intro/verse/chorus/bridge breakdown/outro).\n\n"
        f"{mir_summary}\n"
        f"{schema_contract}"
    )

    text_prompt = (
        "You are a senior music producer crafting an ACE-Music-V1-Flash production prompt from objective "
        "Layer 1 MIR acoustic measurements, temporal energy curve, and Tier-3 CPU instrument tags.\n"
        "Trust the measured BPM and Key as ground truth. Synthesize a vivid, authentic multi-instrument arrangement "
        "and contrasting section cues matching the measured arc_shape and breakdown profile.\n\n"
        f"{mir_summary}\n"
        f"{schema_contract}"
    )
    return agy_prompt, text_prompt


def _resolve_windows_cmd_shim(cli_binary: str) -> tuple[list[str], bool]:
    """Resolve Windows npm `.cmd`/`.bat` shims directly to `[node, entry.js]` to bypass `cmd.exe`.

    Returns `(argv_prefix, is_cmd_script)`. When `is_cmd_script` is True, callers must avoid
    multiline arguments and `cmd.exe` shell metacharacters.
    """
    low = cli_binary.lower()
    if not (low.endswith(".cmd") or low.endswith(".bat")):
        return [cli_binary], False

    shim_path = Path(cli_binary)
    try:
        if shim_path.is_file():
            content = shim_path.read_text(encoding="utf-8", errors="replace")
            # Standard npm .cmd shim references `"%dp0%\node_modules\...\cli.js"` or `"%_prog%"`
            m = re.search(r'"%dp0%[\\/]([^"\r\n]+\.(?:c?m?js))"', content, re.IGNORECASE)
            if m:
                rel = m.group(1).replace("\\", os.sep).replace("/", os.sep)
                js_entry = (shim_path.parent / rel).resolve()
                if js_entry.is_file():
                    node_bin = shutil.which("node")
                    local_node = shim_path.parent / ("node.exe" if sys.platform == "win32" else "node")
                    if local_node.is_file():
                        node_bin = str(local_node)
                    if node_bin:
                        return [node_bin, str(js_entry)], False
    except OSError:
        pass
    return [cli_binary], True


def _call_local_ai_cli(
    audio_path: Path,
    mir: dict[str, Any],
    tagger_result: dict[str, Any],
    cli_id: str,
    cli_binary: str,
    timeout: float = 55.0,
) -> dict[str, Any]:
    """Invoke a detected local AI CLI (`agy`, `claude`, or `codex`) and parse structured JSON output."""
    norm_id = str(cli_id or "").strip().lower()
    if norm_id not in ("agy", "claude", "codex"):
        raise ValueError(f"Unsupported local AI CLI: {cli_id!r}")

    eff_timeout = max(5.0, min(180.0, float(timeout)))
    agy_prompt, text_prompt = _build_local_cli_prompts(audio_path, mir, tagger_result)

    argv_prefix, is_cmd_script = _resolve_windows_cmd_shim(cli_binary)
    stdin_input: str | None = None

    if is_cmd_script:
        # Windows cmd.exe truncates on raw newlines and interprets & | ^ < > %
        if any(ch in str(audio_path) for ch in "&|^<>%"):
            raise RuntimeError(
                f"Local CLI ({norm_id}) skipped: audio path contains unsafe cmd.exe characters on Windows .cmd shim"
            )
        agy_prompt = re.sub(r"[\r\n]+", " ", agy_prompt)
        agy_prompt = re.sub(r"[&|^<>%]", " ", agy_prompt)

    if norm_id == "agy":
        cmd = [
            *argv_prefix,
            "--output-format", "json",
            "--disable-slash-commands",
            "--effort", "low",
            "--print-timeout", f"{int(eff_timeout)}s",
            "--dangerously-skip-permissions",
            "--add-dir", str(audio_path.parent),
            "-p", agy_prompt,
        ]
    elif norm_id == "claude":
        if is_cmd_script:
            cmd = [*argv_prefix, "-p", "-", "--output-format", "json"]
            stdin_input = text_prompt
        else:
            cmd = [*argv_prefix, "-p", text_prompt, "--output-format", "json"]
    else:  # codex
        if is_cmd_script:
            cmd = [*argv_prefix, "exec", "-"]
            stdin_input = text_prompt
        else:
            cmd = [*argv_prefix, "exec", text_prompt]

    run_kwargs: dict[str, Any] = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": eff_timeout + 5.0,
        **windows_no_window_kwargs(force=True),
    }
    if stdin_input is not None:
        run_kwargs["input"] = stdin_input
    else:
        run_kwargs["stdin"] = subprocess.DEVNULL

    proc = subprocess.run(cmd, **run_kwargs)

    if proc.returncode != 0:
        err_detail = (proc.stderr or proc.stdout or "").strip()[:240]
        raise RuntimeError(f"Local CLI ({norm_id}) exited with code {proc.returncode}: {err_detail}")

    stdout_text = (proc.stdout or "").strip()
    if not stdout_text:
        raise RuntimeError(f"Local CLI ({norm_id}) returned empty stdout")

    inner_text = stdout_text
    if norm_id in ("agy", "claude"):
        try:
            outer = json.loads(_extract_json_object_text(stdout_text))
            if isinstance(outer, dict):
                if norm_id == "agy":
                    status = outer.get("status")
                    if status is not None and str(status).upper() != "SUCCESS":
                        err_msg = str(outer.get("error") or outer.get("message") or status)
                        raise RuntimeError(f"agy CLI returned status={status}: {err_msg}")
                    if isinstance(outer.get("response"), str):
                        inner_text = outer["response"]
                    elif isinstance(outer.get("response"), dict):
                        inner_text = json.dumps(outer["response"], ensure_ascii=False)
                else:  # claude
                    if outer.get("is_error"):
                        raise RuntimeError(f"claude CLI reported error: {outer.get('result') or outer.get('error')}")
                    for key in ("result", "response", "content"):
                        val = outer.get(key)
                        if isinstance(val, str) and val.strip():
                            inner_text = val
                            break
                        if isinstance(val, dict):
                            inner_text = json.dumps(val, ensure_ascii=False)
                            break
        except json.JSONDecodeError:
            pass

    parsed = _parse_structured_llm_content(inner_text)
    if not any([
        parsed.get("prompt_en"),
        parsed.get("prompt_zh"),
        parsed.get("caption"),
        parsed.get("instruments"),
        parsed.get("sections"),
    ]):
        raise RuntimeError(f"Local CLI ({norm_id}) output did not contain usable analysis fields")
    return parsed


def test_openai_compatible_provider(
    api_base: str,
    api_key: str,
    model: str,
    timeout: float = 10.0,
) -> dict[str, Any]:
    """Verify connectivity to an OpenAI-compatible API endpoint with SSRF protection."""
    clean_base = str(api_base or "").strip().rstrip("/")
    clean_model = str(model or "").strip()
    clean_key = str(api_key or "").strip()
    if not clean_base:
        return {
            "ok": False,
            "provider": "openai-compatible",
            "message": "API Base URL is required",
            "detail": "Provide an http:// or https:// OpenAI-compatible base URL.",
            "error": "API Base URL is required",
            "latency_ms": 0,
        }
    if not clean_model:
        return {
            "ok": False,
            "provider": "openai-compatible",
            "message": "Model name is required",
            "detail": "Specify a multimodal audio model name (e.g. gpt-4o-audio-preview or Qwen/Qwen2.5-Omni-7B).",
            "error": "Model name is required",
            "latency_ms": 0,
        }

    endpoint = clean_base if clean_base.endswith("/chat/completions") else f"{clean_base}/chat/completions"
    t0 = time.monotonic()
    try:
        parsed_url = _validate_multimodal_url(endpoint)
        eff_timeout = float(timeout)
        if not math.isfinite(eff_timeout):
            raise ValueError("Invalid multimodal timeout: must be a finite number")
        eff_timeout = max(1.0, min(60.0, eff_timeout))

        payload = {
            "model": clean_model,
            "max_tokens": 8,
            "temperature": 0.0,
            "messages": [{"role": "user", "content": "Reply with OK."}],
        }
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if clean_key:
            headers["Authorization"] = f"Bearer {clean_key}"

        req = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        host = (parsed_url.hostname or "").lower()
        if host in ("127.0.0.1", "localhost", "::1"):
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _SafeHttpRedirectHandler())
        else:
            opener = urllib.request.build_opener(_SafeHttpRedirectHandler())

        try:
            with opener.open(req, timeout=eff_timeout) as resp:
                raw_body = resp.read(65536).decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            try:
                detail = exc.read(4096).decode("utf-8", errors="replace")[:300]
            finally:
                exc.close()
            raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc

        latency_ms = int(round((time.monotonic() - t0) * 1000.0))
        try:
            parsed_resp = json.loads(raw_body)
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                "Endpoint returned HTTP 200 but not valid JSON (check API base URL)"
            ) from exc
        if not isinstance(parsed_resp, dict) or not isinstance(parsed_resp.get("choices"), list):
            raise RuntimeError(
                "Endpoint returned HTTP 200 but missing OpenAI chat/completions 'choices' array"
            )
        reply = _extract_chat_content(parsed_resp)
        return {
            "ok": True,
            "provider": "openai-compatible",
            "endpoint": endpoint,
            "model": clean_model,
            "latency_ms": latency_ms,
            "message": f"Connected to {clean_model} ({latency_ms} ms)",
            "detail": reply[:120] if reply else endpoint,
        }
    except Exception as exc:
        latency_ms = int(round((time.monotonic() - t0) * 1000.0))
        err_str = str(exc)
        return {
            "ok": False,
            "provider": "openai-compatible",
            "endpoint": endpoint,
            "model": clean_model,
            "latency_ms": latency_ms,
            "message": f"Connection failed: {err_str}",
            "detail": endpoint,
            "error": err_str,
        }


def _call_multimodal_llm(
    audio_path: Path,
    mir: dict[str, Any],
    top_presets: list[dict[str, Any]],
    cfg: dict[str, Any],
    tagger_result: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Call OpenAI-compatible `POST /chat/completions` with `input_audio` and MIR anchor."""
    api_base = str(cfg.get("api_base") or "").strip().rstrip("/")
    endpoint = api_base if api_base.endswith("/chat/completions") else f"{api_base}/chat/completions"
    parsed_url = _validate_multimodal_url(endpoint)

    model = str(cfg.get("model") or "").strip()
    api_key = str(cfg.get("api_key") or "").strip()
    raw_timeout = cfg.get("timeout")
    if raw_timeout is None or raw_timeout == "":
        timeout = 30.0
    else:
        timeout = float(raw_timeout)
        if not math.isfinite(timeout):
            raise ValueError("Invalid multimodal timeout: must be a finite number")
        timeout = max(1.0, min(120.0, timeout))

    audio_b64, audio_fmt = _prepare_multimodal_audio_snippet(audio_path)

    top_name_en = top_presets[0]["name_en"] if top_presets else "Studio Track"
    desc = mir["descriptors"]
    shared_anchors = _format_audio_anchor_context(mir, tagger_result).strip()
    anchor_text = (
        f"Local MIR + Mandatory CPU ONNX ground-truth anchor: duration={mir['duration_seconds']:.1f}s, "
        f"mode={mir['recommended_mode']}, bpm={mir['bpm']} (confidence={mir['bpm_confidence']:.2f}), "
        f"key={mir['key_label']} ({mir['suggested_mode']}), "
        f"brightness={desc['brightness']}, rhythm={desc['rhythm']}, "
        f"space={desc['space']}, dynamics={desc['dynamics']}.\n{shared_anchors}\n"
        f"Closest built-in preset: {top_name_en}. "
        "Describe ALL audible instruments (lead, counter-melody/solo, harmony, bass, drums/percussion, textures), "
        "section-by-section arrangement contrast (sparse intro/verse vs full chorus vs solo/breakdown bridge vs outro), "
        "vocal style (if present), era, mood, and mix craft without contradicting the measured BPM or key. "
        'Return strict JSON: {"prompt_en": "...", "prompt_zh": "...", "caption": "...", '
        '"instruments": ["inst1", "inst2", ...], '
        '"sections": [{"tag": "Intro", "cue": "..."}, {"tag": "Verse 1", "cue": "..."}, ...]}.'
    )

    payload = {
        "model": model,
        "temperature": 0.3,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are a senior music producer and audio analyst crafting rich, multi-instrument "
                    "ACE-Music-V1-Flash production prompts with dynamic section contrast. "
                    "Trust the local MIR BPM and key measurements as ground truth. "
                    "List every distinct instrument and design contrasting section cues so the arrangement evolves cleanly. "
                    'Respond strictly as JSON with keys: "prompt_en", "prompt_zh", "caption", "instruments", "sections".'
                ),
            },
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": anchor_text},
                    {
                        "type": "input_audio",
                        "input_audio": {
                            "data": audio_b64,
                            "format": audio_fmt,
                        },
                    },
                ],
            },
        ],
    }

    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )

    host = (parsed_url.hostname or "").lower()
    if host in ("127.0.0.1", "localhost", "::1"):
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _SafeHttpRedirectHandler())
    else:
        opener = urllib.request.build_opener(_SafeHttpRedirectHandler())

    try:
        with opener.open(req, timeout=timeout) as resp:
            raw_body = resp.read(1024 * 1024).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        try:
            detail = exc.read(4096).decode("utf-8", errors="replace")[:300]
        finally:
            exc.close()
        raise RuntimeError(f"Multimodal API HTTP {exc.code}: {detail}") from exc

    resp_json = json.loads(raw_body)
    content = _extract_chat_content(resp_json)
    if not content:
        raise RuntimeError("Multimodal API returned empty message content")

    return _parse_structured_llm_content(content)


def analyze_reference_audio(
    audio_path: Path,
    *,
    multimodal_config: dict[str, Any] | None = None,
    cli_config: dict[str, Any] | None = None,
    pipeline_config: dict[str, Any] | None = None,
    models_dir: Path | None = None,
    require_onnx: bool = False,
    allow_fallback: bool = False,
    auto_install_onnx: bool = False,
    progress_cb: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Analyze a reference audio file via Drag-and-Drop Prioritized Fallback Pipeline or legacy configs."""
    def _emit_progress(stage: str, engine: str = "") -> None:
        if progress_cb is None:
            return
        try:
            payload: dict[str, Any] = {"stage": stage}
            if engine:
                payload["engine"] = engine
            progress_cb(payload)
        except Exception:
            pass

    src_path = Path(audio_path).expanduser().resolve()
    _emit_progress("decode")
    sr, stereo, full_duration = _decode_audio_stereo_f32(src_path, max_seconds=MAX_ANALYSIS_SECONDS)
    mir = _compute_mir_features(sr, stereo, full_duration)

    strict_onnx = bool(require_onnx and not allow_fallback)

    # Tier 3: Fast pure-CPU instrument/genre/mood/vocal tagger runs FIRST unconditionally for non-SFX
    # (even when local-cli or openai-compatible is #1) so neural evidence guides modal/ethnic scale
    # fitting, fine-grained preset matching, and bilingual prompt synthesis.
    baseline_analyzer = "local-mir"
    if mir["recommended_mode"] == "sfx":
        tagger_res: dict[str, Any] = {
            "engine": "skipped-sfx",
            "tags": [],
            "genres": [],
            "moods": [],
            "vocals": {"has_vocals": False, "confidence": 0.0, "label": None, "profile": None},
            "model_path": "",
        }
    else:
        _emit_progress("onnx")
        tagger_res = tag_audio_instruments(
            src_path,
            mir=mir,
            models_dir=models_dir,
            require_onnx=strict_onnx,
            auto_install=auto_install_onnx,
        )
        if tagger_res.get("engine") == "onnx-panns" and (
            strict_onnx or tagger_res.get("tags") or tagger_res.get("genres")
        ):
            baseline_analyzer = "onnx-tagger+mir"

    _emit_progress("features")

    modal_profile = analyze_modal_scale_profile(
        mir["chroma"],
        mir["key_root"],
        mir["key_scale"],
        detected_genres=tagger_res.get("genres"),
    )
    spectral_profile = _build_spectral_profile(mir)
    if mir["recommended_mode"] != "sfx":
        mir["suggested_mode"] = modal_profile["primary_mode"]
    mir["modal_profile"] = modal_profile
    mir["spectral_profile"] = spectral_profile

    top_presets = _match_top_presets(mir, tagger_res)
    recommended_preset_id = top_presets[0]["preset_id"] if top_presets else ""
    suggested_blocks, suggested_modular_blocks = _build_suggested_blocks(mir, top_presets)
    prompt_en, prompt_zh, detected_instruments = _synthesize_mir_prompts(mir, top_presets, tagger_res)
    top_preset_obj = PRESET_BY_ID.get(recommended_preset_id)
    if mir["recommended_mode"] == "sfx":
        detected_instrument_roles: list[dict[str, str]] = []
    else:
        preset_roles_map, _ = _extract_preset_instruments(top_preset_obj, mir["descriptors"]["rhythm"])
        merged_roles_map, _ = _merge_neural_instruments_into_roles(
            preset_roles_map,
            tagger_res,
            mir["descriptors"]["rhythm"],
        )
        detected_instrument_roles = _roles_dict_to_list(merged_roles_map)[:12]
        detected_instruments = detected_instruments[:12]
    suggested_sections, suggested_lyrics = _build_suggested_sections(mir, top_presets)

    detected_cli_info = detect_local_ai_clis()
    analyzer = baseline_analyzer
    cli_used: str | None = None
    multimodal_caption: str | None = None
    multimodal_model: str | None = None
    multimodal_error: str | None = None
    pipeline_order: list[str] | None = None

    def _fuse_structured_result(res_obj: dict[str, Any], *, zh_prefix: str) -> None:
        nonlocal prompt_en, prompt_zh, multimodal_caption, detected_instruments
        nonlocal detected_instrument_roles, suggested_sections, suggested_lyrics

        multimodal_caption = res_obj.get("caption") or None

        if res_obj.get("prompt_en"):
            prompt_en = res_obj["prompt_en"]
        elif multimodal_caption:
            prompt_en = f"{multimodal_caption.rstrip('. ')}. {prompt_en}"

        if res_obj.get("prompt_zh"):
            prompt_zh = res_obj["prompt_zh"]
        elif multimodal_caption:
            prompt_zh = f"{prompt_zh}（{zh_prefix}：{multimodal_caption}）"

        mm_inst = res_obj.get("instruments") or []
        if isinstance(mm_inst, list) and mm_inst:
            detected_instruments = [str(x) for x in mm_inst]
            mm_roles = res_obj.get("instrument_roles") or []
            if isinstance(mm_roles, list) and mm_roles:
                detected_instrument_roles = [
                    {
                        "name": str(item.get("name") or "").strip(),
                        "role": str(item.get("role") or _infer_instrument_role(str(item.get("name") or ""))),
                    }
                    for item in mm_roles
                    if isinstance(item, dict) and str(item.get("name") or "").strip()
                ]
            else:
                detected_instrument_roles = [
                    {"name": inst_name, "role": _infer_instrument_role(inst_name)}
                    for inst_name in detected_instruments
                ]
        mm_secs = res_obj.get("sections") or []
        if isinstance(mm_secs, list) and mm_secs and mir["recommended_mode"] != "sfx":
            suggested_sections = mm_secs
            suggested_lyrics = "\n\n".join(
                f"[{s['tag']} - {s['cue']}]" if s.get("cue") else f"[{s['tag']}]"
                for s in suggested_sections
            )

    if pipeline_config is not None:
        ordered = resolve_style_reverse_pipeline(
            pipeline_config.get("priority"),
            pipeline_config.get("enabled"),
        )
        pipeline_order = ordered
        if mir["recommended_mode"] != "sfx":
            fallback_errors: list[str] = []
            for engine in ordered:
                if engine == "local-tagger":
                    analyzer = baseline_analyzer
                    break

                if engine == "local-cli":
                    if os.environ.get("TAPE_DECK_DISABLE_CLI_REVERSE") == "1":
                        continue
                    req_cli = str(pipeline_config.get("cli_id") or "auto").strip().lower()
                    avail_list = detected_cli_info.get("available") or []
                    chosen: dict[str, Any] | None = (
                        (avail_list[0] if avail_list else None)
                        if req_cli == "auto"
                        else next((item for item in avail_list if item.get("id") == req_cli), None)
                    )
                    if chosen is None:
                        if req_cli != "auto":
                            fallback_errors.append(f"Local CLI ({req_cli}) not found")
                        else:
                            fallback_errors.append("No local AI CLI (agy/claude/codex) detected")
                        continue
                    chosen_id = str(chosen["id"])
                    chosen_bin = str(chosen["binary"])
                    raw_cli_timeout = pipeline_config.get("cli_timeout")
                    if raw_cli_timeout in (None, ""):
                        raw_cli_timeout = pipeline_config.get("timeout")
                    cli_timeout = 55.0 if raw_cli_timeout in (None, "") else float(raw_cli_timeout)
                    try:
                        _emit_progress("cli", chosen_id)
                        cli_res = _call_local_ai_cli(
                            src_path,
                            mir,
                            tagger_res,
                            chosen_id,
                            chosen_bin,
                            timeout=cli_timeout,
                        )
                        _emit_progress("fuse", chosen_id)
                        analyzer = f"cli:{chosen_id}+mir"
                        cli_used = chosen_id
                        multimodal_model = f"local-cli:{chosen_id}"
                        _fuse_structured_result(cli_res, zh_prefix=f"本地 CLI ({chosen_id}) 补充")
                        break
                    except Exception as exc:
                        analyzer = baseline_analyzer
                        cli_used = None
                        fallback_errors.append(f"Local CLI ({chosen_id}) fallback: {exc}")
                        continue

                if engine == "openai-compatible":
                    mm_cfg = pipeline_config.get("multimodal_config")
                    api_base_val = str(mm_cfg.get("api_base") or "").strip() if isinstance(mm_cfg, dict) else ""
                    model_val = str(mm_cfg.get("model") or "").strip() if isinstance(mm_cfg, dict) else ""
                    if not (isinstance(mm_cfg, dict) and api_base_val and model_val):
                        fallback_errors.append(
                            "OpenAI-compatible API not configured (api_base/model missing)"
                        )
                        continue
                    try:
                        _emit_progress("multimodal", model_val)
                        mm_res = _call_multimodal_llm(src_path, mir, top_presets, mm_cfg, tagger_result=tagger_res)
                        _emit_progress("fuse", model_val)
                        analyzer = "multimodal+mir"
                        multimodal_model = model_val or None
                        _fuse_structured_result(mm_res, zh_prefix="多模态补充")
                        break
                    except Exception as exc:
                        analyzer = baseline_analyzer
                        fallback_errors.append(f"OpenAI-compatible API fallback: {exc}")
                        continue

            if fallback_errors:
                multimodal_error = "; ".join(fallback_errors)
    elif _should_invoke_multimodal(multimodal_config):
        assert multimodal_config is not None
        try:
            mm_res = _call_multimodal_llm(src_path, mir, top_presets, multimodal_config, tagger_result=tagger_res)
            analyzer = "multimodal+mir"
            multimodal_model = str(multimodal_config.get("model") or "").strip() or None
            _fuse_structured_result(mm_res, zh_prefix="多模态补充")
        except Exception as exc:
            analyzer = baseline_analyzer
            multimodal_error = str(exc)
    elif (
        isinstance(cli_config, dict)
        and cli_config.get("enabled")
        and os.environ.get("TAPE_DECK_DISABLE_CLI_REVERSE") != "1"
        and mir["recommended_mode"] != "sfx"
    ):
        req_cli = str(cli_config.get("cli_id") or "auto").strip().lower()
        avail_list = detected_cli_info.get("available") or []
        chosen = (
            (avail_list[0] if avail_list else None)
            if req_cli == "auto"
            else next((item for item in avail_list if item.get("id") == req_cli), None)
        )

        if chosen is not None:
            chosen_id = str(chosen["id"])
            chosen_bin = str(chosen["binary"])
            raw_cli_timeout = cli_config.get("timeout")
            cli_timeout = 55.0 if raw_cli_timeout in (None, "") else float(raw_cli_timeout)
            try:
                cli_res = _call_local_ai_cli(
                    src_path,
                    mir,
                    tagger_res,
                    chosen_id,
                    chosen_bin,
                    timeout=cli_timeout,
                )
                analyzer = f"cli:{chosen_id}+mir"
                cli_used = chosen_id
                multimodal_model = f"local-cli:{chosen_id}"
                _fuse_structured_result(cli_res, zh_prefix=f"本地 CLI ({chosen_id}) 补充")
            except Exception as exc:
                analyzer = baseline_analyzer
                cli_used = None
                multimodal_error = f"Local CLI ({chosen_id}) fallback: {exc}"
        elif req_cli != "auto":
            multimodal_error = f"Local CLI ({req_cli}) not found; using local Tier-3 fallback"

    if mir["recommended_mode"] == "sfx":
        rec_dur: float | int = round(max(1.0, min(10.0, float(mir["duration_seconds"]))), 1)
    else:
        src_dur = float(mir.get("duration_seconds") or 0.0)
        if src_dur >= 20.0:
            rec_dur = max(30, min(180, int(round(src_dur))))
        else:
            rec_dur = max(30, min(180, int((top_preset_obj or {}).get("duration") or 90)))
    # Upstream ACE-Music defaults to abc=False to avoid single-staff ABC monotony;
    # users can opt-in via the ReverseView checkbox or Studio score toggle.
    recommended_abc = False

    result: dict[str, Any] = {
        "analyzer": analyzer,
        "cli_used": cli_used,
        "tagger_engine": tagger_res.get("engine"),
        "detected_genres": tagger_res.get("genres") or [],
        "detected_moods": tagger_res.get("moods") or [],
        "vocal_detection": tagger_res.get("vocals") or {"has_vocals": False, "confidence": 0.0, "label": None, "profile": None},
        "detected_clis": detected_cli_info["available"],
        "audio_path": str(src_path),
        "source_path": str(src_path),
        "filename": src_path.name,
        "duration_seconds": mir["duration_seconds"],
        "analyzed_seconds": mir["analyzed_seconds"],
        "recommended_duration": rec_dur,
        "recommended_abc": recommended_abc,
        "bpm": mir["bpm"],
        "bpm_confidence": mir["bpm_confidence"],
        "key_root": mir["key_root"],
        "key_scale": mir["key_scale"],
        "key_label": mir["key_label"],
        "suggested_mode": mir["suggested_mode"],
        "key_confidence": mir["key_confidence"],
        "chroma": mir["chroma"],
        "chord_progression": mir.get("chord_progression") or _empty_chord_progression(),
        "modal_profile": modal_profile,
        "spectral_profile": spectral_profile,
        "energy_curve": mir["energy_curve"],
        "segment_profile": mir["segment_profile"],
        "metrics": mir["metrics"],
        "descriptors": mir["descriptors"],
        "recommended_mode": mir["recommended_mode"],
        "top_presets": top_presets,
        "recommended_preset_id": recommended_preset_id,
        "detected_instruments": detected_instruments,
        "detected_instrument_roles": detected_instrument_roles,
        "suggested_sections": suggested_sections,
        "suggested_lyrics": suggested_lyrics,
        "suggested_blocks": suggested_blocks,
        "suggested_modular_blocks": suggested_modular_blocks,
        "prompt_en": prompt_en,
        "prompt_zh": prompt_zh,
        "multimodal_caption": multimodal_caption,
        "multimodal_model": multimodal_model,
        "multimodal_error": multimodal_error,
    }
    if pipeline_order is not None:
        result["pipeline_order"] = pipeline_order
    return result


def _pick_contrasting_bridge_solo(
    lead_instruments: list[str],
    requested_solo: str | None,
) -> tuple[str, str]:
    """Return (solo_en, solo_zh) avoiding exact overlap with existing primary lead instruments."""
    if requested_solo and requested_solo.strip():
        clean = requested_solo.strip()
        return clean, _to_zh_term(clean)

    lead_blob = " ".join(x.lower() for x in lead_instruments)
    for solo_en, solo_zh, clash_kws in _FRESH_TWIST_SOLO_POOL:
        if not any(kw in lead_blob for kw in clash_kws):
            return solo_en, solo_zh
    return _FRESH_TWIST_SOLO_POOL[0][0], _FRESH_TWIST_SOLO_POOL[0][1]


def _adapt_blueprint_sections_for_instrumental(
    blueprint: dict[str, Any],
    roles: dict[str, list[str]],
    rhythm_desc: str,
) -> list[dict[str, str]]:
    """Adapt STRUCTURE_BLUEPRINTS stages into instrumental cues matching active instrumentation."""
    lead_str = ", ".join((roles.get("lead") or [])[:2]) or "expressive primary lead"
    harm_str = ", ".join((roles.get("harmony") or [])[:2]) or "rich harmonic layers"
    bass_str = ", ".join((roles.get("bass") or [])[:1]) or "grounded bassline"
    rhy_str = (
        "spacious drumless flow"
        if rhythm_desc == "ambient" or not (roles.get("rhythm") or [])
        else ", ".join((roles.get("rhythm") or [])[:1])
    )
    tex_str = ", ".join((roles.get("texture") or [])[:1]) or "subtle ambient shimmer"

    adapted: list[dict[str, str]] = []
    for stg in blueprint.get("stages") or []:
        tag = str(stg.get("tag") or "Section").strip()
        cue = str(stg.get("cue") or "").strip()
        if not tag:
            continue
        # Remove vocal-only wording since style-reverse music recipes are instrumental
        cue = re.sub(r"\bintimate\s+lead\s+vocal\b", f"intimate {lead_str}", cue, flags=re.IGNORECASE)
        cue = re.sub(r"\blead\s+vocals?\b", lead_str, cue, flags=re.IGNORECASE)
        cue = re.sub(r"\bstacked\s+vocal\s+harmonies\b", f"stacked {harm_str}", cue, flags=re.IGNORECASE)
        cue = re.sub(r"\bvocal\s+harmonies\b", harm_str, cue, flags=re.IGNORECASE)
        cue = re.sub(r"\bwith\s+ad-libs\b", f"with expressive {lead_str} flourishes", cue, flags=re.IGNORECASE)
        cue = re.sub(r"\bad-libs\b", f"{lead_str} flourishes", cue, flags=re.IGNORECASE)

        tl = tag.lower()
        if "intro" in tl:
            cue = f"{lead_str} and {tex_str} pickup; {cue}" if cue else f"{lead_str} opening motif"
        elif "chorus" in tl or "climax" in tl or "drop" in tl or "reprise" in tl:
            cue = f"{lead_str} with {harm_str}, {bass_str}, and {rhy_str}; {cue}" if cue else f"full {lead_str} peak"
        elif "bridge" in tl or "breakdown" in tl or "solo" in tl:
            cue = (
                f"stripped-back space highlighting {lead_str} over {harm_str}"
                if rhythm_desc == "ambient"
                else f"drums drop back into tight pocket while {lead_str} shines over {harm_str}"
            )
        elif "verse" in tl or "theme" in tl or "motif" in tl:
            cue = f"{lead_str} over restrained {bass_str} and {rhy_str}"
        elif "pre-chorus" in tl or "build" in tl or "development" in tl:
            cue = f"rising {harm_str} and {tex_str} lifting momentum"
        elif "outro" in tl or "coda" in tl:
            cue = f"clean resolving {lead_str} and {harm_str} cadence"

        adapted.append({"tag": tag, "cue": cue.strip(" ;,"), "lyrics": ""})
    return adapted


def _rewrite_sections_for_ensemble(
    sections: list[dict[str, str]],
    roles: dict[str, list[str]],
    rhythm_desc: str,
    bridge_solo_en: str | None = None,
) -> list[dict[str, str]]:
    """Rewrite section cues to reference the swapped mashup ensemble with zero contradiction."""
    lead_str = ", ".join((roles.get("lead") or [])[:2]) or "ensemble lead"
    harm_str = ", ".join((roles.get("harmony") or [])[:2]) or "ensemble harmony"
    bass_str = ", ".join((roles.get("bass") or [])[:1]) or "ensemble bass"
    rhy_str = (
        "spacious drumless flow"
        if rhythm_desc == "ambient" or not (roles.get("rhythm") or [])
        else ", ".join((roles.get("rhythm") or [])[:1])
    )
    tex_str = ", ".join((roles.get("texture") or [])[:1]) or "signature ensemble accents"

    rewritten: list[dict[str, str]] = []
    for sec in sections:
        tag = str(sec.get("tag") or "Section").strip()
        tl = tag.lower()
        if "intro" in tl:
            cue = f"focused {lead_str} and {tex_str} motif pickup establishing the groove"
        elif "verse" in tl or "theme a" in tl or "motif" in tl or "groove" in tl:
            cue = f"restrained pocket spotlighting {lead_str} over {bass_str} and {rhy_str}"
        elif "pre-chorus" in tl or "build" in tl or "development" in tl or "theme b" in tl:
            cue = f"rising harmonic momentum layering {harm_str} and {tex_str}"
        elif "bridge" in tl or "breakdown" in tl or "solo" in tl or "break" in tl:
            solo_focus = bridge_solo_en or lead_str
            cue = (
                f"intimate stripped-back interlude featuring {solo_focus} over {harm_str}"
                if rhythm_desc == "ambient"
                else f"rhythm drops back to tight pocket while {solo_focus} takes spotlight over {harm_str}"
            )
        elif "final" in tl or "climax" in tl or "reprise" in tl or "drop" in tl:
            cue = f"full-ensemble peak with {lead_str}, {harm_str}, {bass_str}, {rhy_str}, and {tex_str}"
        elif "chorus" in tl:
            cue = f"energetic full-arrangement hook with {lead_str}, {harm_str}, {bass_str}, and {rhy_str}"
        elif "outro" in tl or "coda" in tl:
            cue = f"clean resolving turnaround fading with {lead_str} and {tex_str}"
        else:
            cue = f"cohesive arrangement featuring {lead_str}, {harm_str}, and {rhy_str}"
        rewritten.append({"tag": tag, "cue": cue, "lyrics": ""})
    return rewritten


def _clean_mixing_for_recipe(
    mixing: list[str],
    ensemble_id: str | None,
    roles: dict[str, list[str]],
    bpm: int | None,
    key_label: str,
    mode_id: str,
) -> list[str]:
    """Strip conflicting mixing tags and verify zero severity='error' issues via validate_recipe_integrity."""
    deduped: list[str] = []
    seen: set[str] = set()
    for m in mixing:
        clean = str(m).strip()
        if clean and clean.lower() not in seen:
            seen.add(clean.lower())
            deduped.append(clean)

    if ensemble_id and ensemble_id != "nes-2a03-chip":
        deduped = [m for m in deduped if "dry console chip" not in m.lower()]
    is_dry_chip = (ensemble_id == "nes-2a03-chip") or any("dry console chip" in m.lower() for m in deduped)
    if is_dry_chip:
        deduped = [
            m
            for m in deduped
            if not any(
                bad in m.lower()
                for bad in ("cathedral", "hall reverb", "plate reverb", "wooden room", "wide cinematic")
            )
        ]
    elif any("cathedral" in m.lower() for m in deduped):
        deduped = [m for m in deduped if "dry console chip" not in m.lower()]

    # Verify via validate_recipe_integrity and strip any remaining error-inducing reverb clash
    candidate = {
        "instruments": roles,
        "mixing_post": deduped,
        "bpm": bpm,
        "keyscale": key_label,
        "mode_flavor": mode_id,
    }
    errs = [w for w in validate_recipe_integrity(candidate) if w.get("severity") == "error"]
    if any(w.get("code") == "reverb_conflict" for w in errs):
        deduped = [m for m in deduped if "cathedral" not in m.lower()]
    return deduped


def _align_duration_to_sections(duration: int, sections: list[dict[str, str]]) -> int:
    """Keep instrumental reverse duration within sensible musical bounds (30–180s).

    In ACE-Music-V1-Flash, instrumental bracket-only section tags collapse to
    ``[Instrumental]`` in the LM and only serve as DiT timbre/texture hints; they
    do not control LM macro section count. Preserve the user's or reference's
    musical duration without forcibly clamping it to stage-count ranges.
    """
    _ = sections
    return max(30, min(180, int(duration)))


def build_reverse_variation_recipe(
    reverse_result: dict[str, Any],
    *,
    variation_mode: str = "faithful",
    selected_instruments: list[str] | None = None,
    blueprint_id: str | None = None,
    target_ensemble_id: str | None = None,
    bridge_solo: str | None = None,
    macro_id: str | None = None,
) -> dict[str, Any]:
    """Build a controlled 3-mode variation recipe ('faithful', 'fresh-twist', or 'mashup') from a reverse result."""
    raw_mode = str(variation_mode or "faithful").strip().lower()
    mode = raw_mode if raw_mode in ("faithful", "fresh-twist", "mashup") else "faithful"

    recommended_mode = str(reverse_result.get("recommended_mode") or "instrumental").strip().lower()
    is_sfx = recommended_mode == "sfx"

    if is_sfx:
        sfx_dur_raw = (
            reverse_result.get("recommended_duration")
            or reverse_result.get("duration_seconds")
            or 3.0
        )
        try:
            sfx_dur = max(1, min(10, int(round(float(sfx_dur_raw)))))
        except (TypeError, ValueError):
            sfx_dur = 3
        sfx_prompt_en = str(reverse_result.get("prompt_en") or "").strip()
        if not sfx_prompt_en:
            sfx_prompt_en = (
                f"Cinematic studio foley impact crafted around a {sfx_dur}-second envelope with crisp transient attack. "
                "Sound effect only, no musical melody or rhythm loop."
            )
        sfx_prompt_zh = str(reverse_result.get("prompt_zh") or "").strip() or (
            f"约 {sfx_dur} 秒影视拟音短音效，清晰瞬态起音与自然尾音；纯影视音效设计（无背景旋律与循环鼓点）。"
        )
        return {
            "variation_mode": "faithful",
            "prompt_en": sfx_prompt_en,
            "prompt_zh": sfx_prompt_zh,
            "detected_instruments": [],
            "detected_instrument_roles": [],
            "suggested_sections": [],
            "suggested_lyrics": "",
            "recommended_duration": sfx_dur,
            "recommended_abc": False,
            "take_strategy": "twin-seeds",
            "loop_penalty": 1.2,
            "bridge_solo": None,
            "target_ensemble_id": None,
            "suggested_blocks": list(reverse_result.get("suggested_blocks") or []),
        }

    # ---- Music Modes: faithful / fresh-twist / mashup ----
    raw_bpm = reverse_result.get("bpm")
    try:
        bpm = max(40, min(240, int(round(float(raw_bpm))))) if raw_bpm is not None else 110
    except (TypeError, ValueError):
        bpm = 110

    key_label = str(
        reverse_result.get("key_label")
        or reverse_result.get("keyscale")
        or "C major"
    ).strip() or "C major"
    key_scale = str(reverse_result.get("key_scale") or ("minor" if "minor" in key_label.lower() else "major")).lower()
    suggested_mode = str(reverse_result.get("suggested_mode") or ("aeolian" if key_scale == "minor" else "ionian")).lower()

    desc = reverse_result.get("descriptors") or {}
    brightness = str(desc.get("brightness") or "balanced")
    rhythm_desc = str(desc.get("rhythm") or "mid-groove")
    space_desc = str(desc.get("space") or "studio")
    dynamics_desc = str(desc.get("dynamics") or "expressive")

    seg_prof = reverse_result.get("segment_profile") or {}
    arc_shape = str(seg_prof.get("arc_shape") or "steady")
    has_breakdown = bool(seg_prof.get("has_breakdown", False))
    breakdown_pos = float(seg_prof.get("breakdown_position") or 0.62)

    top_preset_id = str(reverse_result.get("recommended_preset_id") or "").strip()
    top_preset = PRESET_BY_ID.get(top_preset_id)
    orig_ensemble_id = str((top_preset or {}).get("ensemble_id") or "").strip()

    # Reconstruct baseline detected_instrument_roles
    base_role_items: list[dict[str, str]] = []
    raw_roles = reverse_result.get("detected_instrument_roles")
    if isinstance(raw_roles, list) and raw_roles:
        for item in raw_roles:
            if isinstance(item, dict) and str(item.get("name") or "").strip():
                nm = str(item["name"]).strip()
                rl = str(item.get("role") or "").strip().lower()
                base_role_items.append({"name": nm, "role": rl if rl in _VALID_ROLES else _infer_instrument_role(nm)})
    elif isinstance(reverse_result.get("detected_instruments"), list) and reverse_result["detected_instruments"]:
        for nm in reverse_result["detected_instruments"]:
            clean = str(nm).strip()
            if clean:
                base_role_items.append({"name": clean, "role": _infer_instrument_role(clean)})
    elif top_preset is not None:
        p_roles, _ = _extract_preset_instruments(top_preset, rhythm_desc)
        base_role_items = _roles_dict_to_list(p_roles)

    # Filter baseline instruments when selected_instruments is supplied (non-empty)
    cleaned_selected = [str(x).strip() for x in (selected_instruments or []) if str(x).strip()]
    base_name_set = {item["name"].lower() for item in base_role_items}
    sel_name_set = {x.lower() for x in cleaned_selected}
    filtered_by_user = bool(cleaned_selected) and (sel_name_set != base_name_set)
    if cleaned_selected:
        base_by_low = {item["name"].lower(): item for item in base_role_items}
        sel_items: list[dict[str, str]] = []
        seen_sel: set[str] = set()
        for nm in cleaned_selected:
            low = nm.lower()
            if low in seen_sel:
                continue
            seen_sel.add(low)
            if low in base_by_low:
                sel_items.append(dict(base_by_low[low]))
            else:
                sel_items.append({"name": nm, "role": _infer_instrument_role(nm)})
        active_role_items = sel_items if sel_items else list(base_role_items)
    else:
        active_role_items = list(base_role_items)

    active_roles = _roles_list_to_dict(active_role_items)

    # Base sections & duration
    base_sections: list[dict[str, str]] = []
    for s in reverse_result.get("suggested_sections") or []:
        if isinstance(s, dict) and str(s.get("tag") or "").strip():
            base_sections.append(
                {
                    "tag": str(s["tag"]).strip(),
                    "cue": str(s.get("cue") or "").strip(),
                    "lyrics": "",
                }
            )
    if not base_sections:
        mir_stub = {
            "recommended_mode": "instrumental",
            "descriptors": {"rhythm": rhythm_desc, "brightness": brightness, "space": space_desc, "dynamics": dynamics_desc},
            "segment_profile": seg_prof,
        }
        base_sections, _ = _build_suggested_sections(
            mir_stub,
            [{"preset_id": top_preset_id}] if top_preset_id else [],
        )

    rec_dur_raw = reverse_result.get("recommended_duration") or (top_preset or {}).get("duration") or 90
    try:
        recommended_duration = max(15, min(240, int(round(float(rec_dur_raw)))))
    except (TypeError, ValueError):
        recommended_duration = 90

    # Existing blocks split into ensembles / modes / mixing
    raw_blocks = [str(b).strip() for b in (reverse_result.get("suggested_blocks") or []) if str(b).strip()]
    base_mixing = [b for b in raw_blocks if b in _MIXING_BY_EN]

    # Optional Variation Macro lookup
    macro = VARIATION_MACRO_BY_ID.get(str(macro_id or "").strip().lower()) if macro_id else None

    effective_bridge_solo: str | None = None
    effective_bridge_solo_zh: str | None = None
    effective_ensemble_id: str | None = None
    take_strategy = "twin-seeds"
    loop_penalty = 1.28

    style_en = str(((top_preset or {}).get("style") or {}).get("en") or "Modern studio arrangement").strip()
    style_zh = str(((top_preset or {}).get("style") or {}).get("zh-CN") or "现代录音室编曲").strip()
    arc_en = str(((top_preset or {}).get("dynamic_arc") or {}).get("en") or "").strip()
    arc_zh = str(((top_preset or {}).get("dynamic_arc") or {}).get("zh-CN") or "").strip()

    if not arc_en:
        arc_en = {
            "steady": "consistent locked groove momentum with subtle textural evolution",
            "gradual-build": "sparse intimate opening swelling steadily into a soaring layered climax",
            "verse-chorus-bridge": "contrasting sparse verses, full-arrangement choruses, stripped-back bridge breakdown, and triumphant finale",
            "explosive": "hushed suspenseful opening surging into high-contrast explosive dynamic peaks",
        }.get(arc_shape, "expressive multi-section dynamic arc")
    if not arc_zh:
        arc_zh = {
            "steady": "稳态推进的清晰律动与细腻织体微调",
            "gradual-build": "稀疏克制起音逐步推升至丰满高潮",
            "verse-chorus-bridge": "主歌收敛、副歌饱满、桥段抽离对比与终极副歌回归",
            "explosive": "克制铺陈骤然推向高反差爆发高潮",
        }.get(arc_shape, "层次分明的多段落动态弧线")

    emotion_en = ""
    emotion_zh = ""
    atmo_en = ""
    atmo_zh = ""
    active_mode_id = suggested_mode
    active_mixing = list(base_mixing)
    active_ensemble_for_blocks = orig_ensemble_id if orig_ensemble_id in ENSEMBLE_BY_ID else ""

    # ---- Mode-specific transformations ----
    if mode == "mashup":
        take_strategy = "safe-vs-creative"
        loop_penalty = 1.30
        req_ens = str(target_ensemble_id or "").strip()
        if req_ens in ENSEMBLE_BY_ID and req_ens != "sfx-foley-rack":
            chosen_ens_id = req_ens
        else:
            chosen_ens_id = "symphony-orchestra" if orig_ensemble_id == "nes-2a03-chip" else "nes-2a03-chip"
        effective_ensemble_id = chosen_ens_id
        active_ensemble_for_blocks = chosen_ens_id
        ens = ENSEMBLE_BY_ID[chosen_ens_id]

        # Build swapped instrumentation from target ensemble kit
        kit = ens.get("kit_instruments") or {}
        swapped_roles: dict[str, list[str]] = {
            "lead": [str(x).strip() for x in (kit.get("lead") or []) if str(x).strip()],
            "harmony": [str(x).strip() for x in (kit.get("harmony") or []) if str(x).strip()],
            "bass": [str(x).strip() for x in (kit.get("bass") or []) if str(x).strip()],
            "rhythm": (
                []
                if rhythm_desc == "ambient"
                else [str(x).strip() for x in (kit.get("rhythm") or []) if str(x).strip()]
            ),
            "texture": [str(x).strip() for x in (kit.get("texture") or []) if str(x).strip()],
        }
        swapped_role_items = _roles_dict_to_list(swapped_roles)
        # If user explicitly selected a subset of the target ensemble's instruments, honor it
        if cleaned_selected:
            sel_low = {x.lower() for x in cleaned_selected}
            matching = [item for item in swapped_role_items if item["name"].lower() in sel_low]
            if matching:
                swapped_role_items = matching
                swapped_roles = _roles_list_to_dict(swapped_role_items)

        active_role_items = swapped_role_items
        active_roles = swapped_roles

        ens_name_en = ens["name"]["en"]
        ens_name_zh = ens["name"]["zh-CN"]
        style_en = f"{ens_name_en} cross-genre re-arrangement preserving the reference groove and dynamic arc"
        style_zh = f"{ens_name_zh}跨界重编（保留参考曲速度律动与分段动态弧线）"

        # Swap mixing to target ensemble's recommended mixing + clean conflict filtering
        active_mixing = list(ens.get("recommended_mixing") or []) + [
            m for m in base_mixing if m not in (ens.get("recommended_mixing") or [])
        ]
        if bridge_solo and bridge_solo.strip():
            effective_bridge_solo = bridge_solo.strip()
            effective_bridge_solo_zh = _to_zh_term(effective_bridge_solo)

    elif mode == "fresh-twist":
        take_strategy = "safe-vs-creative"
        loop_penalty = 1.32
        effective_bridge_solo, effective_bridge_solo_zh = _pick_contrasting_bridge_solo(
            active_roles.get("lead") or [],
            bridge_solo,
        )

    # Apply optional Variation Macro (in fresh-twist or mashup, or explicitly passed)
    if macro is not None:
        if macro.get("mode_flavor"):
            active_mode_id = str(macro["mode_flavor"]).lower()
        if isinstance(macro.get("emotion"), dict):
            emotion_en = str(macro["emotion"].get("en") or "")
            emotion_zh = str(macro["emotion"].get("zh-CN") or "")
        if isinstance(macro.get("dynamic_arc"), dict):
            arc_en = str(macro["dynamic_arc"].get("en") or arc_en)
            arc_zh = str(macro["dynamic_arc"].get("zh-CN") or arc_zh)
        if isinstance(macro.get("atmosphere"), dict):
            atmo_en = str(macro["atmosphere"].get("en") or "")
            atmo_zh = str(macro["atmosphere"].get("zh-CN") or "")
        for mx in macro.get("add_mixing") or []:
            if mx not in active_mixing:
                active_mixing.append(mx)

    # Clean conflicting mixing tags & rebuild suggested_blocks cleanly
    active_mixing = _clean_mixing_for_recipe(
        active_mixing,
        active_ensemble_for_blocks or None,
        active_roles,
        bpm,
        key_label,
        active_mode_id,
    )

    # Apply Blueprint if provided and valid (non-SFX)
    bp = BLUEPRINT_BY_ID.get(str(blueprint_id or "").strip()) if blueprint_id else None
    if bp is not None and str(bp.get("mode") or "") != "sfx":
        sections = _adapt_blueprint_sections_for_instrumental(bp, active_roles, rhythm_desc)
        recommended_duration = int(round(float(bp.get("recommended_duration") or recommended_duration)))
    else:
        sections = [dict(s) for s in base_sections]
        if mode == "mashup":
            sections = _rewrite_sections_for_ensemble(
                sections,
                active_roles,
                rhythm_desc,
                bridge_solo_en=effective_bridge_solo,
            )

    # Inject/update Bridge solo cue for fresh-twist (or explicit bridge_solo)
    if effective_bridge_solo:
        solo_cue = (
            f"stripped-back spacious harmonic bed spotlighting {effective_bridge_solo} before warm reprise"
            if rhythm_desc == "ambient" or not (active_roles.get("rhythm") or [])
            else f"drums drop back to tight stripped-back pocket while {effective_bridge_solo} takes spotlight over fresh harmonic modulation"
        )
        bd_idx = next(
            (
                idx
                for idx, s in enumerate(sections)
                if any(k in s["tag"].lower() for k in ("bridge", "breakdown", "solo", "break", "interlude"))
            ),
            -1,
        )
        if bd_idx >= 0:
            sections[bd_idx]["cue"] = solo_cue
        elif bp is not None and len(sections) <= 4 and len(sections) >= 3:
            # Keep compact blueprints (e.g. short-clip) within their 4-stage duration window
            sections[-2]["tag"] = "Bridge / Solo"
            sections[-2]["cue"] = solo_cue
        else:
            ins_at = max(1, min(len(sections) - 1, int(round(breakdown_pos * len(sections))))) if sections else 0
            sections.insert(ins_at, {"tag": "Bridge", "cue": solo_cue, "lyrics": ""})
    elif has_breakdown and mode == "faithful" and bp is None:
        # Ensure breakdown clarity is preserved
        bd_idx = next(
            (
                idx
                for idx, s in enumerate(sections)
                if any(k in s["tag"].lower() for k in ("bridge", "breakdown", "solo", "break", "interlude"))
            ),
            -1,
        )
        if bd_idx < 0 and sections:
            ins_at = max(1, min(len(sections) - 1, int(round(breakdown_pos * len(sections)))))
            cue_txt = (
                "stripped back to intimate solo reflection before gentle return"
                if rhythm_desc == "ambient"
                else "drums drop back into stripped-back intimate breakdown before final peak"
            )
            sections.insert(ins_at, {"tag": "Bridge", "cue": cue_txt, "lyrics": ""})

    # Keep instrumental duration within sensible musical bounds (30–180s) without stage-count truncation
    recommended_duration = _align_duration_to_sections(recommended_duration, sections)

    suggested_lyrics = "\n\n".join(
        f"[{s['tag']} - {s['cue']}]" if s.get("cue") else f"[{s['tag']}]"
        for s in sections
    )

    # Rebuild suggested_blocks (valid IDs only: ensemble + mode + clean mixing)
    suggested_blocks: list[str] = []
    seen_blk: set[str] = set()

    def _add_blk(val: str) -> None:
        if val and val not in seen_blk:
            seen_blk.add(val)
            suggested_blocks.append(val)

    if active_ensemble_for_blocks in ENSEMBLE_BY_ID:
        _add_blk(active_ensemble_for_blocks)
    if active_mode_id in _MODE_BY_ID:
        _add_blk(active_mode_id)
    for mx in active_mixing:
        if mx in _MIXING_BY_EN:
            _add_blk(mx)

    # ---- Synthesize clean, lint-compliant bilingual prompts ----
    bright_en = {
        "warm": "warm rounded low-mid tone",
        "balanced": "balanced full-spectrum tone",
        "bright": "crisp bright upper-harmonic presence",
    }.get(brightness, "balanced full-spectrum tone")
    bright_zh = {"warm": "温暖圆润中低频音色", "balanced": "均衡全频段音色", "bright": "明亮清脆高频质感"}.get(
        brightness, "均衡全频段音色"
    )
    rhythm_en = {
        "ambient": "spacious unhurried ambient flow",
        "mid-groove": "steady organic mid-tempo groove",
        "driving": "energetic driving rhythmic pulse",
    }.get(rhythm_desc, "steady organic mid-tempo groove")
    rhythm_zh = {"ambient": "舒缓流动的氛围铺陈", "mid-groove": "稳定自然的中速律动", "driving": "紧凑推进的高能节奏"}.get(
        rhythm_desc, "稳定自然的中速律动"
    )
    dyn_en = {
        "compressed": "tight punchy modern mastered dynamics",
        "expressive": "expressive natural musical dynamics",
        "cinematic-swell": "gradually swelling cinematic dynamic arc",
    }.get(dynamics_desc, "expressive natural musical dynamics")
    dyn_zh = {
        "compressed": "紧致饱满的现代压缩动态",
        "expressive": "富有呼吸感的自然动态起伏",
        "cinematic-swell": "由弱渐强的电影级动态推升",
    }.get(dynamics_desc, "富有呼吸感的自然动态起伏")

    # Ensure zero drumless-vs-drums contradiction in prompt
    has_active_rhythm = bool(active_roles.get("rhythm")) and not all(
        "drumless" in r.lower() or "no drums" in r.lower() for r in active_roles["rhythm"]
    )
    clean_rhythm_list = [
        r for r in (active_roles.get("rhythm") or [])
        if not ("drumless" in r.lower() or "no drums" in r.lower())
    ]

    inst_bits: list[str] = []
    if active_roles.get("lead"):
        inst_bits.append(f"led by {', '.join(active_roles['lead'])}")
    if active_roles.get("harmony"):
        inst_bits.append(f"layered with {', '.join(active_roles['harmony'])}")
    if active_roles.get("bass"):
        inst_bits.append(f"anchored by {', '.join(active_roles['bass'])}")
    if has_active_rhythm and clean_rhythm_list:
        inst_bits.append(f"with {', '.join(clean_rhythm_list)}")
    elif rhythm_desc == "ambient" and not has_active_rhythm:
        inst_bits.append("drumless, no drums, no percussion")
    if active_roles.get("texture"):
        inst_bits.append(f"textured with {', '.join(active_roles['texture'])}")
    inst_clause = ", ".join(inst_bits)

    mode_entry = _MODE_BY_ID.get(active_mode_id)
    mode_en = mode_entry["en"] if mode_entry else f"{key_scale} tonality"
    mode_zh = mode_entry["zh-CN"] if mode_entry else key_label

    mix_en = ", ".join(active_mixing) if active_mixing else (
        "authentic dry console chip acoustics"
        if active_ensemble_for_blocks == "nes-2a03-chip"
        else "polished balanced studio room reverb"
    )
    mix_zh = "、".join(_to_zh_term(m) for m in active_mixing) if active_mixing else "精致均衡录音室混响"

    detected_instruments = [item["name"] for item in active_role_items]

    # Faithful with no overrides & already-rich prompt (e.g., Layer 2 multimodal): preserve faithfully if valid
    reuse_original_prompt = (
        mode == "faithful"
        and not filtered_by_user
        and bp is None
        and macro is None
        and bool(str(reverse_result.get("prompt_en") or "").strip())
        and bool(str(reverse_result.get("prompt_zh") or "").strip())
    )

    if reuse_original_prompt:
        prompt_en = str(reverse_result["prompt_en"]).strip()
        prompt_zh = str(reverse_result["prompt_zh"]).strip()
    else:
        twist_en = ""
        twist_zh = ""
        if mode == "fresh-twist" and effective_bridge_solo:
            twist_en = f"fresh creative twist introducing a contrasting {effective_bridge_solo} spotlight in the bridge"
            twist_zh = f"创意改编：桥段抽离伴奏并加入对比鲜明的{effective_bridge_solo_zh or effective_bridge_solo}"
        elif mode == "mashup" and effective_ensemble_id:
            ens_en_lbl = ENSEMBLE_BY_ID[effective_ensemble_id]["name"]["en"]
            ens_zh_lbl = ENSEMBLE_BY_ID[effective_ensemble_id]["name"]["zh-CN"]
            twist_en = f"full timbre mashup re-imagined with {ens_en_lbl}"
            twist_zh = f"音色跨界混搭：完整替换为{ens_zh_lbl}编制"

        ending_en, ending_zh = _resolve_vocal_prompt_phrases(reverse_result.get("vocal_detection"))

        parts_en = [
            f"{style_en} at around {bpm} BPM in {key_label} ({mode_en})",
            inst_clause,
            twist_en,
            f"{emotion_en} mood" if emotion_en else "",
            arc_en,
            f"evoking {atmo_en}" if atmo_en else "",
            f"{rhythm_en}, {bright_en}",
            f"production featuring {mix_en} and {dyn_en}",
            ending_en,
        ]
        prompt_en = ". ".join(p.rstrip(". ") for p in parts_en if p) + "."

        inst_zh_preview = "、".join(_to_zh_term(x) for x in detected_instruments[:6])
        parts_zh = [
            f"{style_zh}；速度约 {bpm} BPM，调性 {key_label}（{mode_zh}）",
            f"核心配器：{inst_zh_preview}" if inst_zh_preview else "",
            twist_zh,
            f"情感色彩：{emotion_zh}" if emotion_zh else "",
            f"动态演进：{arc_zh}" if arc_zh else "",
            f"氛围场景：{atmo_zh}" if atmo_zh else "",
            f"织体呈现{rhythm_zh}与{bright_zh}",
            f"混音采用{mix_zh}及{dyn_zh}",
            ending_zh,
        ]
        prompt_zh = "；".join(p.rstrip("；。 ") for p in parts_zh if p) + "。"

    return {
        "variation_mode": mode,
        "prompt_en": prompt_en,
        "prompt_zh": prompt_zh,
        "detected_instruments": detected_instruments,
        "detected_instrument_roles": active_role_items,
        "suggested_sections": sections,
        "suggested_lyrics": suggested_lyrics,
        "recommended_duration": int(recommended_duration),
        "recommended_abc": False,
        "take_strategy": take_strategy,
        "loop_penalty": loop_penalty,
        "bridge_solo": effective_bridge_solo,
        "target_ensemble_id": effective_ensemble_id,
        "suggested_blocks": suggested_blocks,
    }
