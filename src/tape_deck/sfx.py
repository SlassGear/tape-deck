"""SFX (Film & Cinema Sound Effects) DSP post-processing and objective QA evaluation."""

from __future__ import annotations

import array
import math
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any

from .client import windows_no_window_kwargs


def _read_pcm_stereo_i16(audio_path: Path) -> tuple[int, int, array.array] | None:
    """Decode WAV or MP3/FLAC into interleaved int16 PCM (sample_rate, channels, samples)."""
    if not audio_path.is_file() or audio_path.stat().st_size < 44:
        return None
    if audio_path.suffix.lower() == ".wav":
        try:
            with wave.open(str(audio_path), "rb") as wf:
                if wf.getsampwidth() == 2:
                    sr = wf.getframerate()
                    ch = wf.getnchannels()
                    nframes = wf.getnframes()
                    if sr <= 0 or ch <= 0 or nframes <= 0:
                        return None
                    raw = wf.readframes(nframes)
                    if not raw:
                        return None
                    arr = array.array("h")
                    arr.frombytes(raw[: len(raw) - (len(raw) % (2 * ch))])
                    if len(arr) < ch:
                        return None
                    return sr, ch, arr
        except Exception:
            pass

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return None
    sr = 48000
    ch = 2
    try:
        proc = subprocess.run(
            [
                ffmpeg, "-v", "error", "-i", str(audio_path),
                "-f", "s16le", "-acodec", "pcm_s16le",
                "-ac", str(ch), "-ar", str(sr), "pipe:1",
            ],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=30,
            **windows_no_window_kwargs(force=True),
        )
        if proc.returncode == 0 and len(proc.stdout) >= 4:
            arr = array.array("h")
            arr.frombytes(proc.stdout[: len(proc.stdout) - (len(proc.stdout) % (2 * ch))])
            if len(arr) < ch:
                return None
            return sr, ch, arr
    except Exception:
        return None
    return None


def _write_pcm_output(
    dest_path: Path,
    sr: int,
    ch: int,
    samples: array.array,
) -> None:
    """Write int16 PCM samples to WAV directly or encode MP3/FLAC via ffmpeg."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    ext = dest_path.suffix.lower().lstrip(".")
    if ext == "wav" or not shutil.which("ffmpeg"):
        tmp_path = dest_path.with_suffix(".tmp.wav")
        with wave.open(str(tmp_path), "wb") as wf:
            wf.setnchannels(ch)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(samples.tobytes())
        tmp_path.replace(dest_path)
        return

    with tempfile.TemporaryDirectory(prefix="ace-sfx-enc-") as tmpdir:
        tmp_wav = Path(tmpdir) / "processed.wav"
        with wave.open(str(tmp_wav), "wb") as wf:
            wf.setnchannels(ch)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(samples.tobytes())
        tmp_out = Path(tmpdir) / f"out.{ext}"
        cmd = [shutil.which("ffmpeg") or "ffmpeg", "-y", "-v", "error", "-i", str(tmp_wav)]
        if ext == "mp3":
            cmd.extend(["-codec:a", "libmp3lame", "-b:a", "256k"])
        elif ext == "flac":
            cmd.extend(["-codec:a", "flac"])
        cmd.append(str(tmp_out))
        proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=30, **windows_no_window_kwargs(force=True))
        if proc.returncode == 0 and tmp_out.is_file():
            shutil.move(str(tmp_out), str(dest_path))
        else:
            shutil.copy2(tmp_wav, dest_path)


def process_sfx_audio(
    src_path: Path,
    dest_path: Path | None = None,
    *,
    trim_silence: bool = True,
    silence_threshold_db: float = -45.0,
    fade_edges: bool = True,
    fade_in_ms: float = 5.0,
    fade_out_ms: float = 35.0,
    normalize: bool = True,
    normalize_peak_db: float = -1.0,
    min_keep_sec: float = 0.25,
) -> dict[str, Any]:
    """Post-process generated SFX: smart silence trim, click-free micro fades, peak normalization."""
    target = dest_path or src_path
    decoded = _read_pcm_stereo_i16(src_path)
    if decoded is None:
        return {"processed": False, "reason": "decode_unavailable"}

    sr, ch, samples = decoded
    n_frames = len(samples) // ch
    if n_frames < max(16, int(sr * 0.05)):
        return {"processed": False, "reason": "too_short"}

    orig_dur = n_frames / float(sr)

    # Compute per-frame peak amplitude [0..1]
    frame_peaks = [0.0] * n_frames
    max_amp = 0.0
    for i in range(n_frames):
        base = i * ch
        p = 0
        for c in range(ch):
            v = abs(samples[base + c])
            if v > p:
                p = v
        amp = p / 32768.0
        frame_peaks[i] = amp
        if amp > max_amp:
            max_amp = amp

    if max_amp < 1e-5:
        return {"processed": False, "reason": "silent_audio", "orig_duration": round(orig_dur, 3)}

    start_frame = 0
    end_frame = n_frames

    if trim_silence:
        thresh = max(10.0 ** (silence_threshold_db / 20.0), max_amp * 0.015)
        first_active = next((i for i, a in enumerate(frame_peaks) if a >= thresh), 0)
        last_active = next((i for i in range(n_frames - 1, -1, -1) if frame_peaks[i] >= thresh), n_frames - 1)
        lead_pad = int(sr * 0.015)  # 15ms natural attack lead-in
        tail_pad = int(sr * 0.080)  # 80ms natural tail release
        cand_start = max(0, first_active - lead_pad)
        cand_end = min(n_frames, last_active + 1 + tail_pad)
        if (cand_end - cand_start) >= int(sr * min_keep_sec):
            start_frame = cand_start
            end_frame = cand_end

    trimmed_frames = end_frame - start_frame
    gain = 1.0
    if normalize and max_amp > 1e-5:
        target_peak = 10.0 ** (normalize_peak_db / 20.0)
        gain = min(12.0, target_peak / max_amp)

    fade_in_n = int(sr * (fade_in_ms / 1000.0)) if fade_edges else 0
    fade_out_n = int(sr * (fade_out_ms / 1000.0)) if fade_edges else 0
    fade_in_n = min(fade_in_n, trimmed_frames // 4)
    fade_out_n = min(fade_out_n, trimmed_frames // 3)

    out = array.array("h", [0] * (trimmed_frames * ch))
    new_peak = 0.0
    for idx in range(trimmed_frames):
        env = 1.0
        if fade_in_n > 0 and idx < fade_in_n:
            env *= idx / float(fade_in_n)
        if fade_out_n > 0 and idx >= trimmed_frames - fade_out_n:
            rem = (trimmed_frames - 1) - idx
            env *= max(0.0, rem / float(fade_out_n))
        scale = gain * env
        src_base = (start_frame + idx) * ch
        dst_base = idx * ch
        for c in range(ch):
            val = samples[src_base + c] * scale
            if val > 32767.0:
                val = 32767.0
            elif val < -32768.0:
                val = -32768.0
            iv = int(round(val))
            out[dst_base + c] = iv
            a = abs(iv) / 32768.0
            if a > new_peak:
                new_peak = a

    _write_pcm_output(target, sr, ch, out)
    final_dur = trimmed_frames / float(sr)
    return {
        "processed": True,
        "orig_duration": round(orig_dur, 3),
        "final_duration": round(final_dur, 3),
        "trimmed_ms": round((orig_dur - final_dur) * 1000.0, 1),
        "gain_db": round(20.0 * math.log10(max(gain, 1e-6)), 2),
        "peak_db": round(20.0 * math.log10(max(new_peak, 1e-6)), 2),
    }


def evaluate_sfx_track(
    preset: dict[str, Any],
    audio_path: Path,
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Objective 100-point QA evaluator tailored for short Film & Cinema SFX assets."""
    decoded = _read_pcm_stereo_i16(audio_path)
    if decoded is None:
        return {
            "id": preset.get("id"),
            "total_score": 0.0,
            "grade": "F",
            "passed": False,
            "breakdown": {"duration_fit": 0.0, "signal_quality": 0.0, "spectral_fit": 0.0, "envelope_fit": 0.0},
            "error": "invalid_audio",
        }

    sr, ch, samples = decoded
    n_frames = len(samples) // ch if ch > 0 else 0
    if sr <= 0 or ch <= 0 or n_frames <= 0:
        return {
            "id": preset.get("id"),
            "total_score": 0.0,
            "grade": "F",
            "passed": False,
            "breakdown": {"duration_fit": 0.0, "signal_quality": 0.0, "spectral_fit": 0.0, "envelope_fit": 0.0},
            "error": "invalid_audio",
        }
    actual_dur = n_frames / float(sr)
    raw_target = preset.get("duration") if "duration" in preset else 3.0
    target_dur: float | None = float(raw_target) if raw_target not in (None, "") else None

    # Convert to mono float list (or numpy if available)
    mono = [0.0] * n_frames
    peak = 0.0
    clipped = 0
    sum_sq = 0.0
    for i in range(n_frames):
        base = i * ch
        acc = 0.0
        for c in range(ch):
            v = samples[base + c] / 32768.0
            av = abs(v)
            if av > peak:
                peak = av
            if av >= 0.999:
                clipped += 1
            acc += v
        m = acc / ch
        mono[i] = m
        sum_sq += m * m

    rms = math.sqrt(sum_sq / max(1, n_frames))
    rms_db = 20.0 * math.log10(max(rms, 1e-6))
    peak_db = 20.0 * math.log10(max(peak, 1e-6))
    clipped_ratio = clipped / max(1, len(samples))

    # Active energy coverage & attack/decay shape
    active_thresh = max(0.015, peak * 0.06)
    active_frames = sum(1 for v in mono if abs(v) >= active_thresh)
    active_ratio = active_frames / max(1, n_frames)

    third = max(1, n_frames // 3)
    early_rms = math.sqrt(sum(v * v for v in mono[:third]) / third)
    late_rms = math.sqrt(sum(v * v for v in mono[-third:]) / third)
    swell_db = 20.0 * math.log10(max(late_rms, 1e-6) / max(early_rms, 1e-6))

    # Spectral centroid estimate (via zero-crossing / numpy FFT if available)
    centroid_hz = 1200.0
    try:
        import numpy as np  # type: ignore

        arr_m = np.asarray(mono, dtype=np.float32)
        win = min(4096, max(256, 1 << (len(arr_m).bit_length() - 1)))
        n_w = max(1, len(arr_m) // win)
        blocks = arr_m[: n_w * win].reshape(n_w, win)
        mag = np.abs(np.fft.rfft(blocks * np.hanning(win), axis=1))
        freqs = np.fft.rfftfreq(win, d=1.0 / sr)
        mean_mag = np.mean(mag, axis=0)
        mask = (freqs >= 30) & (freqs <= 14000)
        centroid_hz = float(np.sum(freqs[mask] * mean_mag[mask]) / (np.sum(mean_mag[mask]) + 1e-9))
    except Exception:
        pass

    # 1. Duration fit (25 pts): SFX after trim should be concise (<= target_dur + 0.8s, >= 0.25s)
    if target_dur is None:
        dur_score = 25.0 if actual_dur >= 0.25 else 12.0
    elif 0.25 <= actual_dur <= max(target_dur * 1.25, target_dur + 0.75):
        dur_score = 25.0
    elif actual_dur <= target_dur * 1.6:
        dur_score = 19.0
    else:
        dur_score = 12.0

    # 2. Signal quality (25 pts): healthy loudness, clear peak, no heavy clipping
    sig_score = 25.0
    if rms_db < -34.0 or peak_db < -12.0:
        sig_score -= 8.0
    if clipped_ratio > 0.02:
        sig_score -= 6.0
    if active_ratio < 0.08:
        sig_score -= 6.0

    # 3. Spectral character alignment (25 pts)
    sfx_profile = str(preset.get("sfx_profile") or "impact")
    spec_score = 25.0
    if sfx_profile == "sub-boom" and centroid_hz > 1400:
        spec_score = 18.0
    elif sfx_profile in ("ui-chime", "magic", "blade") and centroid_hz < 350:
        spec_score = 18.0

    # 4. Envelope / transient fit (25 pts)
    env_score = 25.0
    if sfx_profile == "riser":
        if swell_db < -1.0:
            env_score = 18.0
    else:
        # Impacts / stingers / UI should have strong audible punch (crest factor >= 3 dB)
        crest_db = peak_db - rms_db
        if crest_db < 2.0:
            env_score = 19.0

    total = round(dur_score + max(0.0, sig_score) + spec_score + env_score, 1)
    grade = "S" if total >= 95 else ("A" if total >= 90 else ("B" if total >= 80 else "C"))
    return {
        "id": preset.get("id"),
        "name": preset.get("name") or {"zh-CN": preset.get("id"), "en": preset.get("id")},
        "category": preset.get("category", "sfx-cinema-film"),
        "ensemble_id": preset.get("ensemble_id", "sfx-foley-rack"),
        "sfx_profile": sfx_profile,
        "audio_path": str(audio_path),
        "requested": {"bpm": None, "keyscale": "SFX", "duration": target_dur},
        "total_score": total,
        "grade": grade,
        "passed": total >= 90.0,
        "breakdown": {
            "duration_fit": round(dur_score, 1),
            "signal_quality": round(max(0.0, sig_score), 1),
            "spectral_fit": round(spec_score, 1),
            "envelope_fit": round(env_score, 1),
            "plan_adherence": round(dur_score, 1),
            "audio_fidelity": round(max(0.0, sig_score), 1),
            "semantic_alignment": round(spec_score, 1),
            "acoustic_profile": round(env_score, 1),
        },
        "audio_metrics": {
            "valid": True,
            "duration_seconds": round(actual_dur, 2),
            "rms_dbfs": round(rms_db, 1),
            "clipped_ratio": round(clipped_ratio, 5),
            "spectral_centroid_hz": round(centroid_hz, 0),
            "stereo_width": 0.5,
            "onset_density_hz": 0.0,
        },
        "metrics": {
            "target_duration": target_dur,
            "actual_duration": round(actual_dur, 2),
            "rms_db": round(rms_db, 1),
            "peak_db": round(peak_db, 1),
            "clipped_ratio": round(clipped_ratio, 5),
            "centroid_hz": round(centroid_hz, 0),
            "swell_db": round(swell_db, 1),
            "active_ratio": round(active_ratio, 3),
        },
    }
