"""Reference-audio Style Reverse analyzer (Layer 1 zero-dependency MIR + optional Layer 2 Multimodal Audio LLM).

Architecture:
- Layer 1 (Default, 100% offline, pure Python stdlib + optional FFmpeg):
  Decodes audio (max 90s) to stereo float32 PCM, computes onset-flux autocorrelation BPM
  with octave/harmonic disambiguation, Krumhansl-Schmuckler 12-bin Chroma key & mode
  estimation, spectral/stereo/dynamics acoustic metrics, Top-3 preset similarity matching
  against `MUSICIAN_PRESETS`, valid modular block suggestions, and ACE-Music-V1-Flash
  bilingual studio prompts.
- Layer 2 (Optional pluggable Multimodal Audio LLM):
  Sends a compact (<=25s) base64 audio snippet + local MIR ground-truth BPM/Key anchor
  to any OpenAI-compatible `POST /v1/chat/completions` endpoint supporting `input_audio`
  (local vLLM Qwen2-Audio/Qwen2.5-Omni, Music/Audio Flamingo bridge, DashScope, Gemini,
  OpenRouter, OpenAI). Falls back gracefully to Layer 1 on any error.
"""

from __future__ import annotations

import array
import base64
import io
import json
import math
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import wave
from pathlib import Path
from typing import Any

from .client import windows_no_window_kwargs
from .musician import ENSEMBLE_BY_ID, MUSICIAN_PALETTES, MUSICIAN_PRESETS, PRESET_BY_ID

MAX_ANALYSIS_SECONDS: float = 90.0
TARGET_SAMPLE_RATE: int = 22050
MAX_MULTIMODAL_SNIPPET_SECONDS: float = 25.0
MAX_MULTIMODAL_SNIPPET_BYTES: int = 1_500_000
SFX_DURATION_THRESHOLD_SECONDS: float = 10.5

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
        f"Failed to decode '{audio_path.name}'. Install ffmpeg to decode non-WAV audio formats."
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
    acc_mag = [0.0] * half_n
    acc_pow = [0.0] * half_n
    active_wins = 0
    fallback_mag = [0.0] * half_n
    fallback_pow = [0.0] * half_n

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
            active_wins += 1

    if active_wins == 0:
        acc_mag = fallback_mag
        acc_pow = fallback_pow
        active_wins = len(starts)

    inv_w = 1.0 / max(1, active_wins)
    mean_mag = [v * inv_w for v in acc_mag]
    mean_pow = [v * inv_w for v in acc_pow]

    df = sr / float(fft_n)
    low_e = 0.0
    mid_e = 0.0
    high_e = 0.0
    cent_num = 0.0
    cent_den = 0.0
    flat_log_sum = 0.0
    flat_lin_sum = 0.0
    flat_cnt = 0
    chroma = [0.0] * 12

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

        if 80.0 <= freq <= 2400.0:
            midi = 69.0 + 12.0 * math.log2(freq / 440.0)
            pc = int(round(midi)) % 12
            chroma[pc] += mg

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


def _match_top_presets(mir: dict[str, Any]) -> list[dict[str, Any]]:
    """Rank built-in MUSICIAN_PRESETS against extracted MIR profile and return Top-3."""
    is_sfx = mir["recommended_mode"] == "sfx"
    if is_sfx:
        candidates = [p for p in MUSICIAN_PRESETS if _preset_is_sfx(p)]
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
            s_rhy = 20.0 if (p_energy == "low" and not p_perc) else (15.0 if p_energy == "low" else 7.0)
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
        is_rock_punk_chip = is_chiptune_preset or any(
            k in f"{pid.lower()} {cat.lower()} {style_text}"
            for k in ("rock", "punk", "16bit", "16-bit")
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

        if is_dry_chip_profile:
            pure_mono_chip = _is_pure_mono_chip_signature(mir)
            if is_chiptune_preset:
                s_timbre += 20.0 if pure_mono_chip else 14.0
                if (not p_wide) or ("dry" in mix_text):
                    s_timbre += 4.0
                # For slow/gentle mono chip ballads & pastorales, reward gentle chip presets
                # and penalize high-energy percussive boss-battle chip presets.
                if pure_mono_chip and rhythm_d != "driving":
                    if (not p_perc) or p_energy != "high":
                        s_timbre += 12.0
                    elif p_energy == "high" and p_perc:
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
        # game-retro / pop-rock-vocal / lofi-chill over sweeping symphony-orchestra.
        if abs(swell_db) < 1.5 and mid_r >= 0.40 and rhythm_d != "ambient":
            if cat in ("game-retro", "pop-rock-vocal", "lofi-chill"):
                s_timbre += 5.0
            elif cat == "orchestral-cinema":
                s_timbre -= 5.0

        total = max(1, min(99, int(round(s_bpm + s_key + s_rhy + s_space + s_timbre))))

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


def _build_suggested_sections(
    mir: dict[str, Any],
    top_presets: list[dict[str, Any]],
) -> tuple[list[dict[str, str]], str]:
    """Build multi-section dynamic arrangement stages & compiled section-tag lyrics for non-SFX music."""
    if mir["recommended_mode"] == "sfx":
        return [], ""

    top_preset = PRESET_BY_ID.get(top_presets[0]["preset_id"]) if top_presets else None
    raw_secs = (top_preset or {}).get("sections") or []
    sections: list[dict[str, str]] = []
    for sec in raw_secs:
        tag = str(sec.get("tag") or "").strip()
        cue = str(sec.get("cue") or "").strip()
        if not tag:
            continue
        sections.append({"tag": tag, "cue": cue, "lyrics": ""})

    if not sections:
        desc = mir["descriptors"]
        if desc["rhythm"] == "ambient":
            sections = [
                {"tag": "Intro", "cue": "sparse delicate motif entering gently in open space", "lyrics": ""},
                {"tag": "Theme A", "cue": "warm harmonic layer unfolding slowly, drumless breathing flow", "lyrics": ""},
                {"tag": "Development", "cue": "subtle counter-melody and shimmering upper texture entering", "lyrics": ""},
                {"tag": "Quiet Breakdown", "cue": "stripped back to solo lead and sustained bass pedal", "lyrics": ""},
                {"tag": "Reprise", "cue": "full warm harmonic bloom with expressive dynamic swell", "lyrics": ""},
                {"tag": "Outro", "cue": "gradual decrescendo fading cleanly into tranquil room tail", "lyrics": ""},
            ]
        else:
            sections = [
                {"tag": "Intro", "cue": "light airy lead motif pickup with minimal rhythm", "lyrics": ""},
                {"tag": "Verse 1", "cue": "intimate restrained groove, sparse accompaniment leaving clear melodic space", "lyrics": ""},
                {"tag": "Pre-Chorus", "cue": "rising harmonic tension and crisp percussion fill building lift", "lyrics": ""},
                {"tag": "Chorus 1", "cue": "full-band arrival with rich harmony layers, punchy bass, and soaring hook", "lyrics": ""},
                {"tag": "Bridge / Solo", "cue": "drums drop to tight pocket while featured solo instrument takes spotlight over fresh chords", "lyrics": ""},
                {"tag": "Final Chorus", "cue": "triumphant full arrangement peak with counter-melody and rhythmic sparkle", "lyrics": ""},
                {"tag": "Outro", "cue": "crisp melodic turnaround fading cleanly", "lyrics": ""},
            ]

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


def _synthesize_mir_prompts(
    mir: dict[str, Any],
    top_presets: list[dict[str, Any]],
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

    roles, flat_instruments = _extract_preset_instruments(top_preset, desc["rhythm"])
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

    mode_entry = _MODE_BY_ID.get(str(mir["suggested_mode"]))
    mode_en = mode_entry["en"] if mode_entry else f"{mir['key_scale']} tonality"
    mode_zh = mode_entry["zh-CN"] if mode_entry else mir["key_label"]

    bpm = int(mir["bpm"])
    key_label = str(mir["key_label"])

    parts_en = [
        f"{style_en} at around {bpm} BPM in {key_label} ({mode_en})",
        inst_clause,
        arc_en,
        f"{rhythm_en}, {bright_en}",
        f"production featuring {space_en} and {dyn_en}",
        "instrumental",
    ]
    prompt_en = ". ".join(p.rstrip(". ") for p in parts_en if p) + "."

    inst_zh_preview = "、".join(flat_instruments[:6])
    prompt_zh = (
        f"{style_zh}；速度约 {bpm} BPM，调性 {key_label}（{mode_zh}）；"
        + (f"核心配器：{inst_zh_preview}；" if inst_zh_preview else "")
        + (f"动态演进：{arc_zh}；" if arc_zh else "")
        + f"织体呈现{rhythm_zh}与{bright_zh}；"
        f"混音采用{space_zh}及{dyn_zh}；纯音乐（无人声）。"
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
        parsed = urllib.parse.urlparse(newurl)
        if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
            raise ValueError(
                "Invalid multimodal api_base: only http:// and https:// URLs with a hostname are allowed"
            )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _call_multimodal_llm(
    audio_path: Path,
    mir: dict[str, Any],
    top_presets: list[dict[str, Any]],
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """Call OpenAI-compatible `POST /chat/completions` with `input_audio` and MIR anchor."""
    api_base = str(cfg.get("api_base") or "").strip().rstrip("/")
    endpoint = api_base if api_base.endswith("/chat/completions") else f"{api_base}/chat/completions"
    parsed_url = urllib.parse.urlparse(endpoint)
    if parsed_url.scheme.lower() not in ("http", "https") or not parsed_url.hostname:
        raise ValueError(
            "Invalid multimodal api_base: only http:// and https:// URLs with a hostname are allowed"
        )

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
    anchor_text = (
        f"Local MIR ground-truth anchor: duration={mir['duration_seconds']:.1f}s, "
        f"mode={mir['recommended_mode']}, bpm={mir['bpm']} (confidence={mir['bpm_confidence']:.2f}), "
        f"key={mir['key_label']} ({mir['suggested_mode']}), "
        f"brightness={desc['brightness']}, rhythm={desc['rhythm']}, "
        f"space={desc['space']}, dynamics={desc['dynamics']}. "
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

    host = parsed_url.hostname.lower()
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

    cleaned = _strip_json_fence(content)
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            mm_inst: list[str] = []
            raw_inst = parsed.get("instruments")
            if isinstance(raw_inst, list):
                mm_inst = [str(x).strip() for x in raw_inst if str(x).strip()][:12]
            elif isinstance(raw_inst, dict):
                for grp in raw_inst.values():
                    if isinstance(grp, list):
                        for x in grp:
                            s = str(x).strip()
                            if s and s not in mm_inst:
                                mm_inst.append(s)
                mm_inst = mm_inst[:12]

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
                "sections": mm_secs,
            }
    except json.JSONDecodeError:
        pass

    return {
        "prompt_en": "",
        "prompt_zh": "",
        "caption": content,
        "instruments": [],
        "sections": [],
    }


def analyze_reference_audio(
    audio_path: Path,
    *,
    multimodal_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Analyze a reference audio file via Layer 1 local MIR and optional Layer 2 Multimodal Audio LLM."""
    src_path = Path(audio_path).expanduser().resolve()
    sr, stereo, full_duration = _decode_audio_stereo_f32(src_path, max_seconds=MAX_ANALYSIS_SECONDS)
    mir = _compute_mir_features(sr, stereo, full_duration)

    top_presets = _match_top_presets(mir)
    recommended_preset_id = top_presets[0]["preset_id"] if top_presets else ""
    suggested_blocks, suggested_modular_blocks = _build_suggested_blocks(mir, top_presets)
    prompt_en, prompt_zh, detected_instruments = _synthesize_mir_prompts(mir, top_presets)
    suggested_sections, suggested_lyrics = _build_suggested_sections(mir, top_presets)

    analyzer = "local-mir"
    multimodal_caption: str | None = None
    multimodal_model: str | None = None
    multimodal_error: str | None = None

    if _should_invoke_multimodal(multimodal_config):
        assert multimodal_config is not None
        try:
            mm_res = _call_multimodal_llm(src_path, mir, top_presets, multimodal_config)
            analyzer = "multimodal+mir"
            multimodal_model = str(multimodal_config.get("model") or "").strip() or None
            multimodal_caption = mm_res.get("caption") or None

            if mm_res.get("prompt_en"):
                prompt_en = mm_res["prompt_en"]
            elif multimodal_caption:
                prompt_en = f"{multimodal_caption.rstrip('. ')}. {prompt_en}"

            if mm_res.get("prompt_zh"):
                prompt_zh = mm_res["prompt_zh"]
            elif multimodal_caption:
                prompt_zh = f"{prompt_zh}（多模态补充：{multimodal_caption}）"

            mm_inst = mm_res.get("instruments") or []
            if isinstance(mm_inst, list) and mm_inst:
                detected_instruments = [str(x) for x in mm_inst]
            mm_secs = mm_res.get("sections") or []
            if isinstance(mm_secs, list) and mm_secs and mir["recommended_mode"] != "sfx":
                suggested_sections = mm_secs
                suggested_lyrics = "\n\n".join(
                    f"[{s['tag']} - {s['cue']}]" if s.get("cue") else f"[{s['tag']}]"
                    for s in suggested_sections
                )
        except Exception as exc:
            analyzer = "local-mir"
            multimodal_error = str(exc)

    top_preset_obj = PRESET_BY_ID.get(recommended_preset_id)
    rec_dur: float | int = (
        round(max(1.0, min(10.0, float(mir["duration_seconds"]))), 1)
        if mir["recommended_mode"] == "sfx"
        else int((top_preset_obj or {}).get("duration") or 90)
    )
    recommended_abc = mir["recommended_mode"] != "sfx" and len(suggested_sections) >= 4

    return {
        "analyzer": analyzer,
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
        "metrics": mir["metrics"],
        "descriptors": mir["descriptors"],
        "recommended_mode": mir["recommended_mode"],
        "top_presets": top_presets,
        "recommended_preset_id": recommended_preset_id,
        "detected_instruments": detected_instruments,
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
