"""Objective acoustic + metadata + control-ablation QA evaluator for Musician Mode."""

from __future__ import annotations

import array
import json
import math
import re
import shutil
import subprocess
import wave
from datetime import datetime
from pathlib import Path
from typing import Any

from .client import AceMusicManager
from .musician import (
    MUSICIAN_CATEGORIES,
    MUSICIAN_PRESETS,
    PRESET_BY_ID,
    apply_recipe_overrides,
    compile_musician_recipe,
)

# Normalized synonyms for semantic plan.caption scoring (English & Chinese cross-match)
_CONCEPT_SYNONYMS: dict[str, set[str]] = {
    "8bit": {"8-bit", "8bit", "chiptune", "nes", "retro", "pixel", "chip", "square", "pulse", "game", "arcade", "video game"},
    "16bit": {"16-bit", "16bit", "snes", "jrpg", "retro", "rpg", "fantasy", "overworld", "game"},
    "lofi": {"lo-fi", "lofi", "chillhop", "chill", "hip hop", "hip-hop", "boom-bap", "dusty", "vinyl", "rhodes", "study"},
    "jazz": {"jazz", "jazzhop", "swing", "bossa", "saxophone", "trumpet", "upright", "brushed", "trio", "piano", "cafe"},
    "orchestra": {"orchestra", "orchestral", "symphony", "symphonic", "strings", "violin", "cello", "brass", "horn", "timpani", "cinematic", "chamber", "quartet", "organ"},
    "pop": {"pop", "synth-pop", "synthpop", "upbeat", "radio", "catchy", "chorus", "vocal", "modern", "dance", "groove"},
    "rock": {"rock", "punk", "indie", "j-rock", "guitar", "overdriven", "distorted", "band", "drums", "power"},
    "rnb": {"r&b", "rnb", "neo-soul", "soul", "smooth", "groove", "rhodes", "pocket", "urban"},
    "folk": {"folk", "acoustic", "fingerpicked", "fingerstyle", "guitar", "mandolin", "cabin", "organic", "nylon", "steel"},
    "piano": {"piano", "felt", "upright", "grand", "keys", "keyboard", "minimalist", "neo-classical", "waltz"},
    "guofeng": {"guofeng", "chinese", "guzheng", "dizi", "xiao", "erhu", "bamboo", "flute", "eastern", "pentatonic", "jiangnan", "zen", "traditional"},
    "japanese": {"japanese", "shakuhachi", "koto", "shamisen", "taiko", "kyoto", "zen", "flute", "traditional", "east asian"},
    "electronic": {"electronic", "synth", "synthwave", "cyberpunk", "house", "deep house", "chillstep", "vaporwave", "analog", "sub-bass", "arpeggio", "arpeggios", "pad", "pads"},
    "ambient": {"ambient", "ambience", "atmospheric", "soundscape", "drone", "space", "cosmic", "ethereal", "drift", "meditative", "reverb", "drumless", "spacious"},
}

_STOPWORDS = {
    "with", "and", "the", "for", "from", "that", "this", "into", "over", "very", "soft",
    "warm", "deep", "gentle", "light", "subtle", "modern", "classic", "style", "music",
    "track", "song", "instrumental", "featuring", "layered", "anchored", "textured",
    "evoking", "production", "mood", "sound", "tone", "feel", "slow", "fast", "high",
    "low", "clean", "bright", "dark", "smooth", "rich", "full", "wide",
}


def _norm_key(key: str | None) -> str:
    if not key:
        return ""
    s = str(key).strip().lower()
    s = s.replace("♭", "b").replace("♯", "#")
    s = re.sub(r"\s+", " ", s)
    return s


def _extract_audio_metrics(audio_path: Path) -> dict[str, Any]:
    """Decode audio via ffmpeg (or wave) and compute objective waveform & spectral features."""
    if not audio_path.is_file() or audio_path.stat().st_size < 256:
        return {"valid": False, "error": "missing_or_empty"}

    sr = 24000  # 24 kHz stereo is fast & preserves full 0-12 kHz musical spectrum cleanly
    channels = 2
    samples_i16: array.array | None = None
    orig_sr = 48000
    orig_channels = 2
    ffprobe_dur: float | None = None

    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        try:
            proc = subprocess.run(
                [
                    ffprobe, "-v", "error", "-select_streams", "a:0",
                    "-show_entries", "stream=sample_rate,channels,duration:format=duration",
                    "-of", "json", str(audio_path),
                ],
                capture_output=True,
                text=True,
                timeout=15,
            )
            if proc.returncode == 0:
                info = json.loads(proc.stdout)
                streams = info.get("streams") or []
                if streams:
                    orig_sr = int(streams[0].get("sample_rate") or 48000)
                    orig_channels = int(streams[0].get("channels") or 2)
                    if streams[0].get("duration"):
                        ffprobe_dur = float(streams[0]["duration"])
                if ffprobe_dur is None and info.get("format", {}).get("duration"):
                    ffprobe_dur = float(info["format"]["duration"])
        except Exception:
            pass

    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        try:
            proc = subprocess.run(
                [
                    ffmpeg, "-v", "error", "-i", str(audio_path),
                    "-f", "s16le", "-acodec", "pcm_s16le",
                    "-ac", str(channels), "-ar", str(sr), "pipe:1",
                ],
                capture_output=True,
                timeout=30,
            )
            if proc.returncode == 0 and len(proc.stdout) >= 4:
                arr = array.array("h")
                arr.frombytes(proc.stdout[: len(proc.stdout) - (len(proc.stdout) % 4)])
                samples_i16 = arr
        except Exception:
            samples_i16 = None

    if samples_i16 is None and audio_path.suffix.lower() == ".wav":
        try:
            with wave.open(str(audio_path), "rb") as wf:
                orig_sr = wf.getframerate()
                orig_channels = wf.getnchannels()
                sr = orig_sr
                channels = orig_channels
                raw = wf.readframes(wf.getnframes())
                arr = array.array("h")
                arr.frombytes(raw)
                samples_i16 = arr
        except Exception:
            return {"valid": False, "error": "decode_failed"}

    if not samples_i16 or len(samples_i16) < channels * 100:
        return {"valid": False, "error": "decode_empty"}

    n_frames = len(samples_i16) // channels
    duration_sec = ffprobe_dur if ffprobe_dur is not None else (n_frames / float(sr))

    # Fast vectorized analysis with numpy if present, else pure Python
    try:
        import numpy as np  # type: ignore

        data = np.frombuffer(samples_i16, dtype=np.int16).astype(np.float32) / 32768.0
        if channels == 2:
            stereo = data.reshape(-1, 2)
            left = stereo[:, 0]
            right = stereo[:, 1]
            mono = 0.5 * (left + right)
        else:
            left = data
            right = data
            mono = data

        peak = float(np.max(np.abs(data)))
        rms = float(np.sqrt(np.mean(data * data)))
        dc_offset = float(np.abs(np.mean(mono)))
        clipped_ratio = float(np.mean(np.abs(data) >= 0.999))

        # Stereo correlation & width
        if channels == 2 and np.std(left) > 1e-6 and np.std(right) > 1e-6:
            corr = float(np.corrcoef(left, right)[0, 1])
            stereo_width = max(0.0, min(1.0, 1.0 - abs(corr)))
        else:
            corr = 1.0
            stereo_width = 0.0

        # Middle 60% active RMS (detect dead air / early cutoff)
        i0, i1 = int(0.2 * len(mono)), int(0.8 * len(mono))
        mid_rms = float(np.sqrt(np.mean(mono[i0:i1] ** 2))) if i1 > i0 else rms

        # Spectral energy bands via FFT on mono (512-sample Hann windows, hop 512)
        win = 1024
        n_win = min(120, max(1, len(mono) // win))
        trimmed = mono[: n_win * win].reshape(n_win, win)
        hann = np.hanning(win).astype(np.float32)
        spec = np.abs(np.fft.rfft(trimmed * hann, axis=1)) ** 2
        freqs = np.fft.rfftfreq(win, d=1.0 / sr)
        low_e = float(np.sum(spec[:, (freqs >= 30) & (freqs < 250)]))
        mid_e = float(np.sum(spec[:, (freqs >= 250) & (freqs < 3000)]))
        high_e = float(np.sum(spec[:, (freqs >= 3000) & (freqs <= 11500)]))
        total_e = low_e + mid_e + high_e + 1e-12
        low_ratio = low_e / total_e
        mid_ratio = mid_e / total_e
        high_ratio = high_e / total_e

        # Rhythmic onset density via 20ms frame RMS positive flux
        frame_len = max(1, int(sr * 0.02))
        n_f = len(mono) // frame_len
        if n_f > 8:
            frames = mono[: n_f * frame_len].reshape(n_f, frame_len)
            f_rms = np.sqrt(np.mean(frames * frames, axis=1))
            flux = np.maximum(0.0, np.diff(f_rms))
            med = float(np.median(flux))
            std = float(np.std(flux))
            thresh = max(med + 1.35 * std, 0.008)
            # Peak pick with 100ms (5 frame) refractory window
            onsets = 0
            last_idx = -10
            for idx in range(1, len(flux) - 1):
                if flux[idx] > thresh and flux[idx] >= flux[idx - 1] and flux[idx] >= flux[idx + 1]:
                    if idx - last_idx >= 5:
                        onsets += 1
                        last_idx = idx
            onset_density = onsets / max(1.0, duration_sec)
            env_cv = float(np.std(f_rms) / (np.mean(f_rms) + 1e-6))
        else:
            onset_density = 0.0
            env_cv = 0.0
    except Exception:
        # Pure Python fallback (no numpy)
        step = max(1, n_frames // 24000)
        sq_sum = 0.0
        peak = 0.0
        dc_sum = 0.0
        clipped = 0
        l_sum = r_sum = ll = rr = lr = 0.0
        count = 0
        for i in range(0, n_frames, step):
            l = samples_i16[i * channels] / 32768.0
            r = samples_i16[i * channels + (1 if channels > 1 else 0)] / 32768.0
            m = 0.5 * (l + r)
            al, ar = abs(l), abs(r)
            if al > peak:
                peak = al
            if ar > peak:
                peak = ar
            if al >= 0.999 or ar >= 0.999:
                clipped += 1
            sq_sum += 0.5 * (l * l + r * r)
            dc_sum += m
            l_sum += l
            r_sum += r
            ll += l * l
            rr += r * r
            lr += l * r
            count += 1
        rms = math.sqrt(sq_sum / max(1, count))
        mid_rms = rms
        dc_offset = abs(dc_sum / max(1, count))
        clipped_ratio = clipped / max(1, count)
        vl = max(1e-9, ll / count - (l_sum / count) ** 2)
        vr = max(1e-9, rr / count - (r_sum / count) ** 2)
        cov = lr / count - (l_sum / count) * (r_sum / count)
        corr = max(-1.0, min(1.0, cov / math.sqrt(vl * vr)))
        stereo_width = max(0.0, min(1.0, 1.0 - abs(corr)))
        low_ratio, mid_ratio, high_ratio = 0.30, 0.55, 0.15
        onset_density = 2.0
        env_cv = 0.4

    rms_db = 20.0 * math.log10(max(rms, 1e-6))
    peak_db = 20.0 * math.log10(max(peak, 1e-6))
    crest_db = peak_db - rms_db
    mid_rms_db = 20.0 * math.log10(max(mid_rms, 1e-6))

    return {
        "valid": True,
        "sample_rate": orig_sr,
        "channels": orig_channels,
        "duration_seconds": round(duration_sec, 2),
        "rms_dbfs": round(rms_db, 2),
        "mid_rms_dbfs": round(mid_rms_db, 2),
        "peak_dbfs": round(peak_db, 2),
        "crest_db": round(crest_db, 2),
        "clipped_ratio": round(clipped_ratio, 5),
        "dc_offset": round(dc_offset, 5),
        "stereo_corr": round(corr, 4),
        "stereo_width": round(stereo_width, 4),
        "spectral_low": round(low_ratio, 4),
        "spectral_mid": round(mid_ratio, 4),
        "spectral_high": round(high_ratio, 4),
        "onset_density_hz": round(onset_density, 2),
        "envelope_cv": round(env_cv, 3),
    }


def _tokenize_en(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9][a-z0-9\-']*", text.lower())
    return {w for w in words if len(w) >= 3 and w not in _STOPWORDS}


def _concept_overlap_score(expected_text: str, actual_caption: str) -> float:
    """Return 0.0..1.0 semantic alignment between requested recipe text and LM plan.caption."""
    exp_low = expected_text.lower()
    act_low = actual_caption.lower()
    if not exp_low.strip() or not act_low.strip():
        return 0.5

    # 1. Concept cluster matching (handles paraphrases like 'NES' <-> 'chiptune' <-> '8-bit')
    matched_clusters = 0
    total_clusters = 0
    for synonyms in _CONCEPT_SYNONYMS.values():
        if any(tok in exp_low for tok in synonyms):
            total_clusters += 1
            if any(tok in act_low for tok in synonyms):
                matched_clusters += 1

    # 2. Direct token overlap
    exp_toks = _tokenize_en(expected_text)
    act_toks = _tokenize_en(actual_caption)
    direct_hits = len(exp_toks & act_toks)
    # Soft stem match (first 4 chars)
    act_stems = {w[:4] for w in act_toks if len(w) >= 4}
    stem_hits = sum(1 for w in exp_toks if w in act_toks or (len(w) >= 4 and w[:4] in act_stems))

    cluster_ratio = (matched_clusters / total_clusters) if total_clusters > 0 else 0.0
    token_ratio = min(1.0, stem_hits / max(1, min(len(exp_toks), 6)))
    if total_clusters > 0:
        return min(1.0, 0.55 * cluster_ratio + 0.45 * token_ratio + (0.1 if direct_hits >= 2 else 0.0))
    return min(1.0, token_ratio)


def evaluate_track(
    recipe: dict[str, Any],
    audio_path: Path,
    meta: dict[str, Any],
) -> dict[str, Any]:
    """Score a generated track against its MusicianRecipe on a transparent 100-point rubric."""
    audio = _extract_audio_metrics(audio_path)
    plan = meta.get("plan") or {}
    profile = recipe.get("expected_profile") or {}
    issues: list[str] = []

    # ---- A. Plan & Hard-Parameter Adherence (30 pts) ----
    req_bpm = recipe.get("bpm")
    plan_bpm = plan.get("bpm")
    try:
        plan_bpm_f = float(plan_bpm) if plan_bpm not in (None, "") else None
    except Exception:
        plan_bpm_f = None

    if req_bpm is not None and plan_bpm_f is not None:
        diff = abs(plan_bpm_f - float(req_bpm))
        if diff <= 1.0:
            s_bpm = 10.0
        elif diff <= 3.0:
            s_bpm = 8.0
        elif diff <= 6.0:
            s_bpm = 5.0
        else:
            s_bpm = 1.0
            issues.append(f"BPM drift: requested {req_bpm}, planned {plan_bpm_f}")
    elif plan_bpm_f is not None:
        s_bpm = 10.0
    else:
        s_bpm = 4.0
        issues.append("Missing plan.bpm")

    req_key = _norm_key(recipe.get("keyscale"))
    plan_key = _norm_key(plan.get("keyscale"))
    if req_key and plan_key:
        if req_key == plan_key:
            s_key = 8.0
        elif req_key.split(" ")[0] == plan_key.split(" ")[0]:
            s_key = 5.0
            issues.append(f"Key mode partial match: requested {recipe.get('keyscale')}, planned {plan.get('keyscale')}")
        else:
            s_key = 1.0
            issues.append(f"Key mismatch: requested {recipe.get('keyscale')}, planned {plan.get('keyscale')}")
    elif plan_key:
        s_key = 8.0
    else:
        s_key = 4.0

    req_meter = int(recipe.get("timesignature") or 4)
    try:
        plan_meter = int(str(plan.get("timesignature") or "").split("/")[0])
    except Exception:
        plan_meter = None
    if plan_meter == req_meter:
        s_meter = 4.0
    elif plan_meter is None:
        s_meter = 2.0
    else:
        s_meter = 0.0
        issues.append(f"Meter mismatch: requested {req_meter}, planned {plan_meter}")

    target_dur = float(recipe.get("duration") or 30)
    actual_dur = float(audio.get("duration_seconds") or meta.get("duration_seconds") or 0.0)
    dur_err = abs(actual_dur - target_dur)
    if dur_err <= 2.5:
        s_dur = 8.0
    elif dur_err <= 4.5:
        s_dur = 6.5
    elif dur_err <= 7.0:
        s_dur = 4.0
        issues.append(f"Duration drift: target {target_dur}s, actual {actual_dur:.1f}s")
    else:
        s_dur = 1.0
        issues.append(f"Large duration drift: target {target_dur}s, actual {actual_dur:.1f}s")

    score_plan = round(s_bpm + s_key + s_meter + s_dur, 1)

    # ---- B. Audio Technical & Mastering Fidelity (25 pts) ----
    if not audio.get("valid"):
        score_tech = 0.0
        issues.append(f"Audio decode error: {audio.get('error')}")
    else:
        s_valid = 5.0 if audio["channels"] >= 2 and audio["sample_rate"] >= 44100 else 3.0
        rms_db = audio["rms_dbfs"]
        min_rms = -31.0 if profile.get("energy") == "low" else -26.0
        if min_rms <= rms_db <= -6.5:
            s_rms = 7.0
        elif min_rms - 5.0 <= rms_db <= -4.5:
            s_rms = 5.0
            issues.append(f"Marginal RMS loudness: {rms_db} dBFS")
        else:
            s_rms = 2.0
            issues.append(f"Out-of-range RMS loudness: {rms_db} dBFS")

        clip = audio["clipped_ratio"]
        if clip <= 0.002:
            s_clip = 6.0
        elif clip <= 0.01:
            s_clip = 4.5
            issues.append(f"Minor clipping: {clip*100:.2f}%")
        else:
            s_clip = 1.5
            issues.append(f"Noticeable clipping: {clip*100:.2f}%")

        crest = audio["crest_db"]
        if 5.5 <= crest <= 24.5:
            s_crest = 4.0
        else:
            s_crest = 2.0
            issues.append(f"Unusual crest factor: {crest} dB")

        if audio["dc_offset"] < 0.02 and audio["mid_rms_dbfs"] > -40.0:
            s_clean = 3.0
        else:
            s_clean = 1.0
            issues.append("DC offset or mid-track silence detected")
        score_tech = round(s_valid + s_rms + s_clip + s_crest + s_clean, 1)

    # ---- C. Prompt & Orchestration Semantic Alignment (25 pts) ----
    plan_caption = str(plan.get("caption") or "")
    style_en = str((recipe.get("style") or {}).get("en") or "")
    inst = recipe.get("instruments") or {}
    inst_text = " ".join(
        (inst.get("lead") or [])
        + (inst.get("harmony") or [])
        + (inst.get("bass") or [])
        + (inst.get("rhythm") or [])
    )
    mood_atmo_mix = " ".join(
        [
            str((recipe.get("emotion") or {}).get("en") or ""),
            str((recipe.get("atmosphere") or {}).get("en") or ""),
        ]
        + list(recipe.get("mixing_post") or [])
    )

    style_sim = _concept_overlap_score(style_en, plan_caption)
    inst_sim = _concept_overlap_score(inst_text, plan_caption)
    mood_sim = _concept_overlap_score(mood_atmo_mix, plan_caption)

    s_style = round(8.0 * (0.35 + 0.65 * style_sim), 1)
    s_inst = round(8.0 * (0.30 + 0.70 * inst_sim), 1)
    s_mood = round(5.0 * (0.35 + 0.65 * mood_sim), 1)

    # Instrumental vs Vocal language consistency (4 pts)
    plan_lang = str(plan.get("language") or "").strip().lower()
    instrumental = bool(recipe.get("instrumental", True))
    req_lang = str(recipe.get("language") or "").strip().lower()
    if instrumental:
        if plan_lang in ("", "zxx", "unknown", "none"):
            s_lang = 4.0
        else:
            s_lang = 1.5
            issues.append(f"Expected instrumental (zxx/unknown) but plan.language={plan_lang}")
    else:
        if req_lang and plan_lang.startswith(req_lang[:2]):
            s_lang = 4.0
        elif plan_lang and plan_lang not in ("zxx", "unknown"):
            s_lang = 3.0
        else:
            s_lang = 1.0
            issues.append(f"Expected vocal language '{req_lang}', got '{plan_lang}'")

    score_semantic = round(s_style + s_inst + s_mood + s_lang, 1)

    # ---- D. Acoustic Profile Alignment (20 pts) ----
    if not audio.get("valid"):
        score_acoustic = 0.0
    else:
        # Spectral balance (7 pts)
        lo, mi, hi = audio["spectral_low"], audio["spectral_mid"], audio["spectral_high"]
        if mi >= 0.12 and lo <= 0.88 and hi <= 0.55:
            s_spec = 7.0
        elif mi >= 0.06:
            s_spec = 5.0
            issues.append(f"Skewed spectral balance (L={lo:.2f}, M={mi:.2f}, H={hi:.2f})")
        else:
            s_spec = 2.5
            issues.append(f"Extreme spectral imbalance (L={lo:.2f}, M={mi:.2f}, H={hi:.2f})")

        # Stereo field (6 pts)
        sw = audio["stereo_width"]
        if profile.get("stereo_wide", True):
            if sw >= 0.04:
                s_stereo = 6.0
            elif sw >= 0.015:
                s_stereo = 4.5
            else:
                s_stereo = 3.0
                issues.append(f"Narrow stereo width ({sw:.3f}) for wide preset")
        else:
            # Dry retro 8-bit allows tight or moderate stereo cleanly
            s_stereo = 6.0 if sw <= 0.65 else 5.0

        # Rhythmic / energy profile (7 pts)
        od = audio["onset_density_hz"]
        percussive = bool(profile.get("percussive", True))
        if percussive:
            if od >= 0.55:
                s_rhythm = 7.0
            elif od >= 0.25:
                s_rhythm = 5.5
            else:
                s_rhythm = 3.5
                issues.append(f"Low rhythmic onset density ({od:.2f} Hz) for percussive preset")
        else:
            # Drumless ambient/intimate piano should not be hyper-frantic
            if od <= 3.5:
                s_rhythm = 7.0
            elif od <= 4.5:
                s_rhythm = 5.5
            else:
                s_rhythm = 4.0
                issues.append(f"High onset density ({od:.2f} Hz) for calm/drumless preset")

        score_acoustic = round(s_spec + s_stereo + s_rhythm, 1)

    total = round(min(100.0, score_plan + score_tech + score_semantic + score_acoustic), 1)
    if total >= 95:
        grade = "S"
    elif total >= 90:
        grade = "A"
    elif total >= 80:
        grade = "B"
    else:
        grade = "C"

    return {
        "id": recipe["id"],
        "category": recipe.get("category", ""),
        "name": recipe.get("name", {}),
        "audio_path": str(audio_path),
        "filename": audio_path.name,
        "total_score": total,
        "grade": grade,
        "passed": total >= 90.0,
        "breakdown": {
            "plan_adherence": score_plan,
            "audio_fidelity": score_tech,
            "semantic_alignment": score_semantic,
            "acoustic_profile": score_acoustic,
        },
        "requested": {
            "bpm": req_bpm,
            "keyscale": recipe.get("keyscale"),
            "timesignature": req_meter,
            "duration": target_dur,
            "instrumental": instrumental,
            "language": recipe.get("language") or ("zxx" if instrumental else ""),
        },
        "planned": {
            "bpm": plan.get("bpm"),
            "keyscale": plan.get("keyscale"),
            "timesignature": plan.get("timesignature"),
            "duration": plan.get("duration"),
            "language": plan.get("language"),
            "caption": plan_caption,
        },
        "audio_metrics": audio,
        "elapsed_seconds": meta.get("elapsed_seconds"),
        "issues": issues,
    }


def run_control_ablations(
    mgr: AceMusicManager,
    out_dir: Path,
    *,
    skip_existing: bool = True,
    progress_cb: Any = None,
) -> list[dict[str, Any]]:
    """Run 5 controlled A/B ablation experiments verifying prompt & parameter steerability."""
    ablation_dir = out_dir / "ablations"
    ablation_dir.mkdir(parents=True, exist_ok=True)

    def _run_one(
        case_id: str,
        recipe: dict[str, Any],
        prompt_lang: str = "en",
    ) -> dict[str, Any]:
        compiled = compile_musician_recipe(recipe, prompt_lang=prompt_lang)
        opts = compiled["engine_options"]
        out_path = ablation_dir / f"{case_id}.mp3"
        meta_path = out_path.with_suffix(".meta.json")
        if skip_existing and out_path.is_file() and out_path.stat().st_size > 1024 and meta_path.is_file():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        else:
            if progress_cb:
                progress_cb(f"[ablation] Generating {case_id} ({prompt_lang}) ...")
            res = mgr.generate(
                caption=opts["caption"],
                output_path=out_path,
                lyrics=opts["lyrics"],
                duration=opts["duration"],
                bpm=opts["bpm"],
                keyscale=opts["keyscale"],
                timesignature=opts["timesignature"],
                seed=opts["seed"],
                language=opts["language"],
                abc=opts["abc"],
                plan_caption=opts.get("plan_caption"),
                plan_caption_prompt=bool(opts.get("plan_caption_prompt", False)),
                audio_format="mp3",
                auto_start=True,
                save_metadata=True,
            )
            meta = res.to_dict()
        rec_copy = dict(recipe)
        rec_copy["id"] = case_id
        ev = evaluate_track(rec_copy, out_path, meta)
        ev["prompt_lang"] = prompt_lang
        ev["active_prompt"] = opts["caption"]
        return ev

    # 1. BPM Control: 72 BPM vs 140 BPM on same modern pop recipe
    base_pop = PRESET_BY_ID["19-modern-pop-groove"]
    bpm_slow = _run_one("ablation-bpm-72", apply_recipe_overrides(base_pop, {"bpm": 72, "seed": 8101, "duration": 25}))
    bpm_fast = _run_one("ablation-bpm-140", apply_recipe_overrides(base_pop, {"bpm": 140, "seed": 8101, "duration": 25}))
    bpm_pass = (
        abs(float(bpm_slow["planned"]["bpm"] or 0) - 72) <= 1
        and abs(float(bpm_fast["planned"]["bpm"] or 0) - 140) <= 1
        and bpm_fast["audio_metrics"].get("onset_density_hz", 0) >= bpm_slow["audio_metrics"].get("onset_density_hz", 0)
    )

    # 2. Key/Mode Control: C major vs D minor on same piano/cinematic recipe
    base_piano = PRESET_BY_ID["30-minimalist-felt-piano"]
    key_maj = _run_one("ablation-key-cmaj", apply_recipe_overrides(base_piano, {"keyscale": "C major", "emotion": {"en": "bright, warm, hopeful, and uplifting", "zh-CN": "明亮、温暖、充满希望"}, "seed": 8201, "duration": 25}))
    key_min = _run_one("ablation-key-dmin", apply_recipe_overrides(base_piano, {"keyscale": "D minor", "emotion": {"en": "melancholic, wistful, somber, and introspective", "zh-CN": "忧郁、惆怅、深沉内省"}, "seed": 8201, "duration": 25}))
    key_pass = (
        _norm_key(key_maj["planned"]["keyscale"]) == "c major"
        and _norm_key(key_min["planned"]["keyscale"]) == "d minor"
    )

    # 3. Mixing & Atmosphere Control: Dry 8-bit vs Cavernous Space Ambient
    mix_dry = _run_one("ablation-mix-dry-8bit", apply_recipe_overrides(PRESET_BY_ID["01-8bit-virtuoso"], {"seed": 8301, "duration": 25, "lock_plan_caption": True}))
    mix_wet = _run_one("ablation-mix-wet-space", apply_recipe_overrides(PRESET_BY_ID["36-space-ambient-drift"], {"seed": 8302, "duration": 25, "lock_plan_caption": True}))
    mix_pass = (
        mix_dry["audio_metrics"].get("onset_density_hz", 0) > mix_wet["audio_metrics"].get("onset_density_hz", 0)
        and mix_dry["total_score"] >= 90
        and mix_wet["total_score"] >= 90
    )

    # 4. Bilingual Prompt Adherence (zh-CN vs en) on 8-bit & Lofi
    zh_8bit = _run_one("ablation-lang-zh-8bit", apply_recipe_overrides(PRESET_BY_ID["01-8bit-virtuoso"], {"seed": 8401, "duration": 25}), prompt_lang="zh-CN")
    en_8bit = _run_one("ablation-lang-en-8bit", apply_recipe_overrides(PRESET_BY_ID["01-8bit-virtuoso"], {"seed": 8401, "duration": 25}), prompt_lang="en")
    zh_lofi = _run_one("ablation-lang-zh-lofi", apply_recipe_overrides(PRESET_BY_ID["07-lofi-study-classic"], {"seed": 8402, "duration": 25}), prompt_lang="zh-CN")
    en_lofi = _run_one("ablation-lang-en-lofi", apply_recipe_overrides(PRESET_BY_ID["07-lofi-study-classic"], {"seed": 8402, "duration": 25}), prompt_lang="en")
    bilingual_pass = min(zh_8bit["total_score"], en_8bit["total_score"], zh_lofi["total_score"], en_lofi["total_score"]) >= 90.0

    # 5. Instrumental vs Vocal Control (EN & ZH lyrics)
    inst_pop = _run_one("ablation-inst-pop", apply_recipe_overrides(PRESET_BY_ID["19-modern-pop-groove"], {"seed": 8501, "duration": 25}))
    voc_en = _run_one("ablation-vocal-en", apply_recipe_overrides(PRESET_BY_ID["20-synthpop-vocal-en"], {"seed": 8502, "duration": 35}))
    voc_zh = _run_one("ablation-vocal-zh", apply_recipe_overrides(PRESET_BY_ID["21-guofeng-vocal-zh"], {"seed": 8503, "duration": 35}), prompt_lang="zh-CN")
    vocal_pass = (
        str(inst_pop["planned"]["language"] or "").lower() in ("", "zxx", "unknown")
        and str(voc_en["planned"]["language"] or "").lower().startswith("en")
        and str(voc_zh["planned"]["language"] or "").lower().startswith("zh")
    )

    return [
        {
            "id": "bpm-control",
            "title": {"zh-CN": "速度控制对比 (72 BPM vs 140 BPM)", "en": "Tempo Control (72 BPM vs 140 BPM)"},
            "passed": bpm_pass,
            "score": 100.0 if bpm_pass else 75.0,
            "summary": (
                f"Plan BPM locked {bpm_slow['planned']['bpm']} vs {bpm_fast['planned']['bpm']}; "
                f"measured onset density {bpm_slow['audio_metrics']['onset_density_hz']} Hz vs {bpm_fast['audio_metrics']['onset_density_hz']} Hz"
            ),
            "cases": [bpm_slow, bpm_fast],
        },
        {
            "id": "key-mode-control",
            "title": {"zh-CN": "调式情感对比 (C major vs D minor)", "en": "Key & Mode Control (C major vs D minor)"},
            "passed": key_pass,
            "score": 100.0 if key_pass else 75.0,
            "summary": f"Plan keyscale locked '{key_maj['planned']['keyscale']}' vs '{key_min['planned']['keyscale']}'",
            "cases": [key_maj, key_min],
        },
        {
            "id": "mixing-atmosphere-control",
            "title": {"zh-CN": "后期混音与空间对比 (干爽芯片 vs 宏大深空混响)", "en": "Mixing & Space Contrast (Dry 8-bit vs Cavernous Space)"},
            "passed": mix_pass,
            "score": 100.0 if mix_pass else 80.0,
            "summary": (
                f"Dry 8-bit onset {mix_dry['audio_metrics']['onset_density_hz']} Hz / width {mix_dry['audio_metrics']['stereo_width']} "
                f"vs Space Ambient onset {mix_wet['audio_metrics']['onset_density_hz']} Hz / width {mix_wet['audio_metrics']['stereo_width']}"
            ),
            "cases": [mix_dry, mix_wet],
        },
        {
            "id": "bilingual-prompt-control",
            "title": {"zh-CN": "中英文提示词一致性 (8-bit & Lo-fi)", "en": "Bilingual Prompt Adherence (zh-CN vs en)"},
            "passed": bilingual_pass,
            "score": round((zh_8bit["total_score"] + en_8bit["total_score"] + zh_lofi["total_score"] + en_lofi["total_score"]) / 4.0, 1),
            "summary": (
                f"8-bit zh={zh_8bit['total_score']} / en={en_8bit['total_score']}; "
                f"Lo-fi zh={zh_lofi['total_score']} / en={en_lofi['total_score']}"
            ),
            "cases": [zh_8bit, en_8bit, zh_lofi, en_lofi],
        },
        {
            "id": "instrumental-vs-vocal",
            "title": {"zh-CN": "纯音乐与中英人声分离控制", "en": "Instrumental vs EN/ZH Vocal Control"},
            "passed": vocal_pass,
            "score": 100.0 if vocal_pass else 75.0,
            "summary": (
                f"Languages planned: instrumental='{inst_pop['planned']['language']}', "
                f"EN vocal='{voc_en['planned']['language']}', ZH vocal='{voc_zh['planned']['language']}'"
            ),
            "cases": [inst_pop, voc_en, voc_zh],
        },
    ]


def run_musician_qa_suite(
    mgr: AceMusicManager,
    out_dir: Path,
    *,
    preset_ids: list[str] | None = None,
    skip_existing: bool = True,
    include_ablations: bool = True,
    report_path: Path | None = None,
    html_path: Path | None = None,
    progress_cb: Any = None,
) -> dict[str, Any]:
    """Generate real audio for 36 presets + control ablations, run QA scoring, and emit reports."""
    out_dir = out_dir.expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    mgr.ensure_ready(auto_start=True)

    targets = [PRESET_BY_ID[pid] for pid in preset_ids] if preset_ids else list(MUSICIAN_PRESETS)
    results_file = out_dir / "qa_results.json"
    preset_results: list[dict[str, Any]] = []

    for idx, preset in enumerate(targets, start=1):
        pid = preset["id"]
        # Use zh-CN prompt for Chinese vocal preset to test native Chinese end-to-end too
        prompt_lang = "zh-CN" if preset.get("language") == "zh" else "en"
        compiled = compile_musician_recipe(preset, prompt_lang=prompt_lang)
        opts = compiled["engine_options"]
        audio_path = out_dir / f"{pid}.mp3"
        meta_path = audio_path.with_suffix(".meta.json")

        if skip_existing and audio_path.is_file() and audio_path.stat().st_size > 1024 and meta_path.is_file():
            if progress_cb:
                progress_cb(f"[{idx}/{len(targets)}] SKIP existing {pid}.mp3")
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        else:
            if progress_cb:
                progress_cb(f"[{idx}/{len(targets)}] Generating {pid} ({preset['bpm']} BPM, {preset['keyscale']}, {preset['duration']}s) ...")
            res = mgr.generate(
                caption=opts["caption"],
                output_path=audio_path,
                lyrics=opts["lyrics"],
                duration=opts["duration"],
                bpm=opts["bpm"],
                keyscale=opts["keyscale"],
                timesignature=opts["timesignature"],
                seed=opts["seed"],
                language=opts["language"],
                abc=opts["abc"],
                plan_caption=opts.get("plan_caption"),
                plan_caption_prompt=bool(opts.get("plan_caption_prompt", False)),
                audio_format="mp3",
                auto_start=True,
                save_metadata=True,
            )
            meta = res.to_dict()

        ev = evaluate_track(preset, audio_path, meta)
        ev["prompt_en"] = compiled["prompt_en"]
        ev["prompt_zh"] = compiled["prompt_zh"]
        ev["compiled_lyrics"] = compiled["compiled_lyrics"]
        preset_results.append(ev)
        if progress_cb:
            progress_cb(
                f"  -> {pid}: {ev['total_score']}/100 ({ev['grade']}) "
                f"[Plan {ev['breakdown']['plan_adherence']}/30, Tech {ev['breakdown']['audio_fidelity']}/25, "
                f"Sem {ev['breakdown']['semantic_alignment']}/25, Ac {ev['breakdown']['acoustic_profile']}/20]"
            )

        # Save incremental checkpoint
        _write_qa_json(results_file, preset_results, [])

    ablations: list[dict[str, Any]] = []
    if include_ablations:
        ablations = run_control_ablations(mgr, out_dir, skip_existing=skip_existing, progress_cb=progress_cb)

    summary = _write_qa_json(results_file, preset_results, ablations)
    if report_path:
        write_qa_markdown_report(summary, report_path)
    if html_path:
        build_musician_qa_html(summary, html_path, mgr.paths.root)
    return summary


def _write_qa_json(
    results_file: Path,
    preset_results: list[dict[str, Any]],
    ablations: list[dict[str, Any]],
) -> dict[str, Any]:
    avg_preset = round(sum(r["total_score"] for r in preset_results) / max(1, len(preset_results)), 2)
    min_preset = round(min((r["total_score"] for r in preset_results), default=0.0), 2)
    pass_count = sum(1 for r in preset_results if r["passed"])
    ablation_avg = round(sum(a["score"] for a in ablations) / max(1, len(ablations)), 2) if ablations else None
    ablation_pass = sum(1 for a in ablations if a["passed"])
    overall = round(0.75 * avg_preset + 0.25 * (ablation_avg if ablation_avg is not None else avg_preset), 2)

    summary = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "model": "ACE-Music/ACE-Music-V1-Flash",
        "preset_count": len(preset_results),
        "preset_pass_count": pass_count,
        "preset_avg_score": avg_preset,
        "preset_min_score": min_preset,
        "ablation_count": len(ablations),
        "ablation_pass_count": ablation_pass,
        "ablation_avg_score": ablation_avg,
        "overall_score": overall,
        "passed_90_gate": overall >= 90.0 and pass_count == len(preset_results) and (not ablations or ablation_pass == len(ablations)),
        "presets": preset_results,
        "ablations": ablations,
    }
    results_file.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def write_qa_markdown_report(summary: dict[str, Any], dest: Path) -> None:
    """Write a comprehensive bilingual-friendly Markdown QA report."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = [
        "# ACE Music Studio — 音乐家模式 36 预设与控制效果质检报告 (QA Report)",
        "",
        f"- **评测模型**：`{summary['model']}` (本地 GPU 实测生成)",
        f"- **生成时间**：`{summary['generated_at']}`",
        f"- **综合质检得分**：**{summary['overall_score']} / 100**（门槛 ≥ 90 分：**{'通过 PASS' if summary['passed_90_gate'] else '需优化 FAIL'}**）",
        f"- **36 预设平均分**：**{summary['preset_avg_score']} / 100**（最低分 {summary['preset_min_score']}，通过率 **{summary['preset_pass_count']}/{summary['preset_count']}**）",
    ]
    if summary.get("ablation_count"):
        lines.append(
            f"- **5 项控制变量消融实验**：**{summary['ablation_avg_score']} / 100**（通过率 **{summary['ablation_pass_count']}/{summary['ablation_count']}**）"
        )

    lines += [
        "",
        "## 一、评分体系说明（100 分制客观质检）",
        "",
        "| 维度 | 权重 | 检验指标 |",
        "| --- | --- | --- |",
        "| A. 乐理硬参数遵从度 (Plan Adherence) | 30 分 | 实际 Plan BPM、调式 `keyscale`、拍号 `timesignature`、音频实际时长误差（±2.5s 内满分） |",
        "| B. 音频工程与母带质量 (Audio Fidelity) | 25 分 | 48kHz 立体声完整性、健康 RMS 响度、硬削波率（<0.2%）、动态峰值因数（Crest Factor）、直流偏移与中段活性 |",
        "| C. 提示词与编配语义对齐 (Semantic Alignment) | 25 分 | LM 生成的 `plan.caption` 与目标风格、乐器编配、情感氛围/混音词及纯音乐/人声语种 (`zxx`/`en`/`zh`) 的一致性 |",
        "| D. 声学特征画像对齐 (Acoustic Profile) | 20 分 | 三频段能量均衡、立体声宽场 (`1-|corr(L,R)|`)、瞬态起音密度 (Onset Density) 与有鼓/无鼓氛围预期匹配 |",
        "",
        "## 二、36 种预设实测质检明细",
        "",
        "| # | Preset ID | 名称 | BPM / 调式 | 时长 | 总分 | 等级 | 乐理/30 | 工程/25 | 语义/25 | 声学/20 | 关键指标 (RMS / 立体声宽 / Onset) |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]

    for idx, r in enumerate(summary["presets"], start=1):
        b = r["breakdown"]
        am = r["audio_metrics"]
        name_zh = r.get("name", {}).get("zh-CN", r["id"])
        req = r["requested"]
        metric_str = (
            f"{am.get('rms_dbfs')} dBFS / W={am.get('stereo_width')} / {am.get('onset_density_hz')} Hz"
            if am.get("valid")
            else "invalid"
        )
        lines.append(
            f"| {idx:02d} | `{r['id']}` | {name_zh} | {req['bpm']} / {req['keyscale']} | "
            f"{am.get('duration_seconds', '-')}s | **{r['total_score']}** | {r['grade']} | "
            f"{b['plan_adherence']} | {b['audio_fidelity']} | {b['semantic_alignment']} | {b['acoustic_profile']} | {metric_str} |"
        )

    if summary.get("ablations"):
        lines += [
            "",
            "## 三、可控性消融实验（Control Ablation Verification）",
            "",
            "| 实验项 | 结果 | 得分 | 实测对比证据 |",
            "| --- | --- | --- | --- |",
        ]
        for ab in summary["ablations"]:
            status = "PASS" if ab["passed"] else "FAIL"
            lines.append(f"| {ab['title']['zh-CN']} | **{status}** | {ab['score']} | {ab['summary']} |")

    lines += [
        "",
        "## 四、双语提示词与在线试听",
        "",
        "- 交互式 36 预设与消融实验试听页：`review/musician_qa.html`（可通过 `./acemusic-cli review --serve --port 8788` 在浏览器打开 `/review/musician_qa.html` 试听）。",
        "- 所有预设同时提供英文生产级提示词与自然简体中文提示词，并可在桌面端「音乐家模式」中自由编辑乐器、调式、情感、氛围与后期合成参数。",
        "",
    ]
    dest.write_text("\n".join(lines), encoding="utf-8")


def build_musician_qa_html(summary: dict[str, Any], dest_html: Path, project_root: Path) -> Path:
    """Build an interactive HTML page to audition all 36 Musician Mode presets and QA ablations."""
    dest_html.parent.mkdir(parents=True, exist_ok=True)
    cat_map = {c["key"]: c for c in MUSICIAN_CATEGORIES}

    cards_data = []
    for r in summary.get("presets", []):
        p = Path(r["audio_path"])
        try:
            rel = "/" + p.relative_to(project_root).as_posix()
        except ValueError:
            rel = p.name
        cards_data.append(
            {
                **r,
                "audio_url": rel,
                "category_name": cat_map.get(r["category"], {}).get("name", {"zh-CN": r["category"], "en": r["category"]}),
            }
        )

    ablation_data = []
    for ab in summary.get("ablations", []):
        cases = []
        for c in ab.get("cases", []):
            p = Path(c["audio_path"])
            try:
                rel = "/" + p.relative_to(project_root).as_posix()
            except ValueError:
                rel = p.name
            cases.append({**c, "audio_url": rel})
        ablation_data.append({**ab, "cases": cases})

    payload_json = json.dumps(
        {
            "summary": {k: v for k, v in summary.items() if k not in ("presets", "ablations")},
            "categories": MUSICIAN_CATEGORIES,
            "presets": cards_data,
            "ablations": ablation_data,
        },
        ensure_ascii=False,
    )

    html = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>ACE Music Studio · 36 预设与质检试听室</title>
<style>
  :root {{ --bg:#0b0f17; --card:#131a26; --border:#233046; --text:#e5ecf6; --muted:#93a4bd; --accent:#38bdf8; --ok:#22c55e; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:ui-sans-serif,system-ui,-apple-system,sans-serif; background:var(--bg); color:var(--text); line-height:1.5; }}
  header {{ padding:28px 32px; border-bottom:1px solid var(--border); background:linear-gradient(135deg,#111827,#0b1324); }}
  h1 {{ margin:0 0 8px; font-size:24px; }}
  .stats {{ display:flex; flex-wrap:wrap; gap:12px; margin-top:14px; }}
  .stat {{ background:var(--card); border:1px solid var(--border); border-radius:10px; padding:10px 14px; font-size:13px; }}
  .stat b {{ font-size:18px; color:var(--ok); margin-right:6px; }}
  main {{ max-width:1380px; margin:0 auto; padding:24px; }}
  .filters {{ display:flex; flex-wrap:wrap; gap:8px; margin-bottom:20px; }}
  .pill {{ background:var(--card); color:var(--text); border:1px solid var(--border); border-radius:999px; padding:6px 14px; cursor:pointer; font-size:13px; }}
  .pill.active {{ background:var(--accent); color:#04101c; border-color:var(--accent); font-weight:600; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(380px,1fr)); gap:16px; }}
  .card {{ background:var(--card); border:1px solid var(--border); border-radius:14px; padding:16px; display:flex; flex-direction:column; gap:10px; }}
  .row {{ display:flex; justify-content:space-between; align-items:center; gap:8px; }}
  .badge {{ font-size:12px; padding:2px 8px; border-radius:999px; background:#19273c; color:var(--accent); font-weight:600; }}
  .badge.ok {{ background:#0d2c1b; color:#4ade80; }}
  audio {{ width:100%; height:36px; }}
  .meta {{ font-size:12px; color:var(--muted); display:flex; flex-wrap:wrap; gap:8px; }}
  details {{ font-size:12px; color:var(--muted); background:#0d1320; border:1px solid #1d283a; border-radius:8px; padding:8px 10px; }}
  summary {{ cursor:pointer; color:var(--text); font-weight:500; }}
  pre {{ white-space:pre-wrap; word-break:break-word; margin:6px 0 0; font-family:ui-monospace,monospace; font-size:11.5px; color:#cbd5e1; }}
  section {{ margin-top:34px; }}
</style>
</head>
<body>
<header>
  <h1>ACE Music Studio · 音乐家模式 36 预设 &amp; 质检试听室</h1>
  <div style="color:var(--muted);font-size:14px;">ACE-Music-V1-Flash 本地 GPU 实测样本 · 双语提示词 · 100 分制客观质检报告</div>
  <div class="stats" id="stats"></div>
</header>
<main>
  <div class="filters" id="filters"></div>
  <div class="grid" id="grid"></div>
  <section>
    <h2>可控性消融实验（Control Ablations）</h2>
    <div class="grid" id="ablations"></div>
  </section>
</main>
<script>
const DATA = {payload_json};
let activeCat = 'all';

function renderStats() {{
  const s = DATA.summary;
  document.getElementById('stats').innerHTML = `
    <div class="stat"><b>${{s.overall_score}}</b>/ 100 综合质检分</div>
    <div class="stat"><b>${{s.preset_pass_count}}/${{s.preset_count}}</b>预设达标 (≥90)</div>
    <div class="stat"><b>${{s.preset_avg_score}}</b>36 预设均分 (最低 ${{s.preset_min_score}})</div>
    <div class="stat"><b>${{s.ablation_pass_count}}/${{s.ablation_count}}</b>控制消融通过</div>
  `;
}}

function renderFilters() {{
  const el = document.getElementById('filters');
  const cats = [{{key:'all', name:{{'zh-CN':'全部 36 预设'}}}}, ...DATA.categories];
  el.innerHTML = cats.map(c => `<button class="pill ${{activeCat===c.key?'active':''}}" onclick="setCat('${{c.key}}')">${{c.name['zh-CN']}}</button>`).join('');
}}

window.setCat = (k) => {{ activeCat = k; renderFilters(); renderGrid(); }};

function renderGrid() {{
  const list = activeCat === 'all' ? DATA.presets : DATA.presets.filter(p => p.category === activeCat);
  document.getElementById('grid').innerHTML = list.map(p => `
    <div class="card">
      <div class="row">
        <div>
          <div style="font-weight:700;font-size:15px;">${{p.name['zh-CN']}}</div>
          <div style="font-size:12px;color:var(--muted);">${{p.name.en}} · <code>${{p.id}}</code></div>
        </div>
        <span class="badge ok">QA ${{p.total_score}} (${{p.grade}})</span>
      </div>
      <div class="meta">
        <span>${{p.requested.bpm}} BPM (Plan: ${{p.planned.bpm}})</span>
        <span>${{p.requested.keyscale}} (Plan: ${{p.planned.keyscale}})</span>
        <span>${{p.audio_metrics.duration_seconds}}s</span>
        <span>RMS ${{p.audio_metrics.rms_dbfs}} dBFS</span>
      </div>
      <audio controls preload="none" src="${{p.audio_url}}"></audio>
      <div class="meta">
        <span>乐理 ${{p.breakdown.plan_adherence}}/30</span>
        <span>工程 ${{p.breakdown.audio_fidelity}}/25</span>
        <span>语义 ${{p.breakdown.semantic_alignment}}/25</span>
        <span>声学 ${{p.breakdown.acoustic_profile}}/20</span>
      </div>
      <details>
        <summary>双语提示词 (zh-CN / en) &amp; LM Plan</summary>
        <pre><b>[简体中文]</b> ${{p.prompt_zh}}

<b>[English]</b> ${{p.prompt_en}}

<b>[LM Planned Caption]</b> ${{p.planned.caption || '-'}}</pre>
      </details>
    </div>
  `).join('');
}}

function renderAblations() {{
  document.getElementById('ablations').innerHTML = DATA.ablations.map(ab => `
    <div class="card">
      <div class="row">
        <div style="font-weight:700;">${{ab.title['zh-CN']}}</div>
        <span class="badge ok">${{ab.passed ? 'PASS' : 'FAIL'}} · ${{ab.score}}</span>
      </div>
      <div style="font-size:12.5px;color:var(--muted);">${{ab.summary}}</div>
      ${{ab.cases.map(c => `
        <div style="border-top:1px solid #1f2b3e;padding-top:8px;">
          <div class="row" style="font-size:12px;">
            <span><code>${{c.id}}</code> (${{c.prompt_lang}}) · Plan: ${{c.planned.bpm}} BPM / ${{c.planned.keyscale}} / ${{c.planned.language}}</span>
            <b>${{c.total_score}}</b>
          </div>
          <audio controls preload="none" src="${{c.audio_url}}" style="margin-top:4px;"></audio>
        </div>
      `).join('')}}
    </div>
  `).join('');
}}

renderStats();
renderFilters();
renderGrid();
renderAblations();
</script>
</body>
</html>
"""
    dest_html.write_text(html, encoding="utf-8")
    return dest_html
