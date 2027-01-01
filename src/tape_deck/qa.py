"""Objective acoustic + metadata + 6-axis control-effectiveness QA evaluator for Tape Deck."""

from __future__ import annotations

import array
import contextlib
import copy
import json
import math
import os
import re
import shutil
import subprocess
import wave
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

from .catalog_world_folk import MODE_SCALE_INTERVALS
from .client import AceMusicManager, windows_no_window_kwargs
from .data_folder import set_aside
from .home_move import _write_json_atomic
from .musician import (
    ENSEMBLE_BY_ID,
    ENSEMBLE_KITS,
    INSTRUMENT_FAMILIES,
    MUSICIAN_CATEGORIES,
    MUSICIAN_PALETTES,
    MUSICIAN_PRESETS,
    PRESET_AUDIO_MANIFEST,
    PRESET_BY_ID,
    STARTER_COMBOS,
    STRUCTURE_BLUEPRINTS,
    analyze_structure_duration_fit,
    apply_recipe_overrides,
    compile_modular_composition,
    compile_musician_recipe,
    get_preset_or_variant,
    iter_all_preset_variants,
    preset_to_modular,
    validate_recipe_integrity,
)
from .qa_chiptune import (
    evaluate_chiptune_hardware,
    infer_analyzer_domain,
    infer_purity_profile,
)
from .qa_standards import build_qa_inspection_payload
from .sfx import evaluate_sfx_track, process_sfx_audio

# Normalized synonyms for semantic plan.caption scoring (English & Chinese cross-match)
_CONCEPT_SYNONYMS: dict[str, set[str]] = {
    "8bit": {"8-bit", "8bit", "chiptune", "nes", "retro", "pixel", "chip", "square", "pulse", "game", "arcade", "video game"},
    "16bit": {"16-bit", "16bit", "snes", "jrpg", "retro", "rpg", "fantasy", "overworld", "game"},
    "lofi": {"lo-fi", "lofi", "chillhop", "chill", "hip hop", "hip-hop", "boom-bap", "dusty", "vinyl", "rhodes", "study"},
    "jazz": {"jazz", "jazzhop", "swing", "bossa", "saxophone", "trumpet", "upright", "brushed", "trio", "piano", "cafe"},
    "orchestra": {"orchestra", "orchestral", "symphony", "symphonic", "strings", "violin", "cello", "brass", "horn", "timpani", "cinematic", "chamber", "quartet", "organ"},
    "pop": {"pop", "synth-pop", "synthpop", "citypop", "city-pop", "upbeat", "radio", "catchy", "chorus", "vocal", "modern", "dance", "groove", "dx7", "1980s"},
    "citypop": {"citypop", "city-pop", "city pop", "japanese", "1980s", "80s", "dx7", "slap", "brass", "strings", "urban", "tokyo", "breezy", "pop-funk", "pop", "funk"},
    "funk": {"funk", "funky", "groove", "groovy", "slap", "slap-bass", "clavinet", "wah", "wah-wah", "horns", "brass", "pocket", "syncopated", "disco", "danceable"},
    "rock": {"rock", "punk", "indie", "j-rock", "guitar", "overdriven", "distorted", "band", "drums", "power"},
    "rnb": {"r&b", "rnb", "neo-soul", "soul", "smooth", "groove", "rhodes", "pocket", "urban"},
    "folk": {"folk", "acoustic", "fingerpicked", "fingerstyle", "guitar", "mandolin", "cabin", "organic", "nylon", "steel"},
    "piano": {"piano", "felt", "upright", "grand", "keys", "keyboard", "minimalist", "neo-classical", "waltz"},
    "guofeng": {"guofeng", "chinese", "guzheng", "dizi", "xiao", "erhu", "bamboo", "flute", "eastern", "pentatonic", "jiangnan", "zen", "traditional", "pipa", "tanggu", "yangqin", "wuxia", "sizhu", "guqin", "ruan", "shang", "zhi", "gong", "yu"},
    "japanese": {"japanese", "shakuhachi", "koto", "shamisen", "taiko", "kyoto", "zen", "flute", "traditional", "east asian", "hirajoshi", "miyakobushi", "ryukyu", "okinawa", "okinawan", "sanshin", "matsuri", "tsugaru", "shinobue"},
    "nordic": {"nordic", "viking", "skaldic", "tagelharpa", "kravik", "lyre", "bukkehorn", "lur", "nyckelharpa", "hardanger", "shamanic", "frame drum", "fjord", "drone", "ritual", "neo-folk", "folk"},
    "celtic": {"celtic", "irish", "scottish", "highland", "uilleann", "pipes", "bagpipe", "fiddle", "tin whistle", "whistle", "bouzouki", "bodhran", "reel", "jig", "folk"},
    "silkroad": {"silk road", "middle eastern", "arabic", "oud", "ney", "darbuka", "riq", "qanun", "hijaz", "maqam", "caravan", "desert", "oriental", "folk"},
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

_VALID_ICONS = {
    "gamepad", "headphones", "crown", "mic", "coffee", "sparkles", "home", "swords",
    "compass", "shield", "sprout", "book", "cloud-rain", "disc", "sunset", "moon",
    "mountain", "wand", "timer", "music", "orbit", "radio", "flower", "guitar",
    "flame", "wine", "waves", "trees", "feather", "piano", "scroll", "wind",
    "zap", "activity", "globe",
}

_NOTE_TO_PC = {
    "c": 0, "c#": 1, "db": 1, "d": 2, "d#": 3, "eb": 3, "e": 4, "f": 5,
    "f#": 6, "gb": 6, "g": 7, "g#": 8, "ab": 8, "a": 9, "a#": 10, "bb": 10, "b": 11,
}


def _norm_key(key: str | None) -> str:
    if not key:
        return ""
    s = str(key).strip().lower()
    s = s.replace("♭", "b").replace("♯", "#")
    s = re.sub(r"\s+", " ", s)
    return s


def audit_music_options_catalog() -> dict[str, Any]:
    """Tier-1 Static QA: Audit every instrument, ensemble, motif, mode, emotion, mixing option, and 36 presets."""
    checks: list[dict[str, Any]] = []
    errors: list[str] = []
    warnings: list[str] = []

    # 1. Categories & Icons (8 categories including dedicated Game BGM, Retro Chiptune & Film SFX)
    cat_keys = {c.get("key") for c in MUSICIAN_CATEGORIES}
    cat_ok = len(MUSICIAN_CATEGORIES) == 8 and "game-bgm" in cat_keys and "game-retro" in cat_keys
    if not cat_ok:
        errors.append(f"Expected 8 categories including 'game-bgm' and 'game-retro', found {len(MUSICIAN_CATEGORIES)}: {sorted(cat_keys)}")
    for c in MUSICIAN_CATEGORIES:
        if not c.get("name", {}).get("zh-CN") or not c.get("name", {}).get("en"):
            errors.append(f"Category {c.get('key')} missing bilingual name")
        if c.get("icon") not in _VALID_ICONS:
            errors.append(f"Category {c.get('key')} has invalid icon: {c.get('icon')}")
        if c.get("default_ensemble") not in ENSEMBLE_BY_ID:
            errors.append(f"Category {c.get('key')} references unknown ensemble: {c.get('default_ensemble')}")
    checks.append({"name": f"{len(MUSICIAN_CATEGORIES)} Categories + Icons + Default Ensembles", "passed": cat_ok and not errors})

    # 2. Ensembles & Native Role Coverage (8 ensembles x 5 roles)
    ens_errors: list[str] = []
    for ens in ENSEMBLE_KITS:
        eid = ens["id"]
        if ens.get("icon") not in _VALID_ICONS:
            ens_errors.append(f"Ensemble {eid} invalid icon")
        for role in ("lead", "harmony", "bass", "rhythm", "texture"):
            role_opts = MUSICIAN_PALETTES["instruments"][role]
            native_cnt = sum(1 for o in role_opts if eid in (o.get("ensembles") or []))
            if native_cnt == 0:
                ens_errors.append(f"Ensemble {eid} has 0 native options in role '{role}'")
            if not ens.get("kit_instruments", {}).get(role):
                ens_errors.append(f"Ensemble {eid} missing kit_instruments[{role}]")
        mix_native = sum(1 for m in MUSICIAN_PALETTES["mixing_post"] if eid in (m.get("ensembles") or []))
        if mix_native == 0:
            ens_errors.append(f"Ensemble {eid} has 0 native mixing FX options")
    errors.extend(ens_errors)
    checks.append({"name": f"{len(ENSEMBLE_KITS)} Ensemble Racks × 5-Channel Native Coverage", "passed": len(ens_errors) == 0})

    # 3. Palette Bilingual & Affinity Reference Integrity
    pal_errors: list[str] = []
    inst_total = 0
    for role, items in MUSICIAN_PALETTES["instruments"].items():
        for it in items:
            inst_total += 1
            if not it.get("en") or not it.get("zh-CN"):
                pal_errors.append(f"Instrument in {role} missing en/zh-CN")
            for eid in it.get("ensembles") or []:
                if eid not in ENSEMBLE_BY_ID:
                    pal_errors.append(f"Instrument '{it.get('en')}' links unknown ensemble '{eid}'")
    for group in ("motifs", "mode_flavors", "emotions", "dynamic_arcs", "atmospheres", "mixing_post"):
        for it in MUSICIAN_PALETTES.get(group, []):
            if not it.get("en") or not it.get("zh-CN"):
                pal_errors.append(f"Option in {group} missing en/zh-CN")
            for eid in it.get("ensembles") or []:
                if eid not in ENSEMBLE_BY_ID:
                    pal_errors.append(f"Option '{it.get('en')}' in {group} links unknown ensemble '{eid}'")
    errors.extend(pal_errors)
    checks.append({
        "name": f"Bilingual & Link Integrity ({inst_total} instruments, {len(MUSICIAN_PALETTES['motifs'])} motifs, {len(MUSICIAN_PALETTES['mode_flavors'])} modes, {len(MUSICIAN_PALETTES['mixing_post'])} FX)",
        "passed": len(pal_errors) == 0,
    })

    # 4. All Presets & Non-Default Variants Integrity, Icons, Bilingual Compile, Structure-Duration Fit & Audio Manifest
    preset_errors: list[str] = []
    modular_errors: list[str] = []
    structure_errors: list[str] = []
    variant_errors: list[str] = []
    non_default_variant_count = 0

    for p in MUSICIAN_PRESETS:
        pid = p["id"]
        if isinstance(p.get("variants"), list):
            vlist = p["variants"]
            if not vlist or vlist[0].get("id") != "default" or not vlist[0].get("is_default"):
                variant_errors.append(f"Preset {pid} variants[0] must be id='default' with is_default=True")
            seen_vids: set[str] = set()
            for idx_v, v in enumerate(vlist):
                vid = str(v.get("id") or "").strip()
                if not vid or vid in seen_vids:
                    variant_errors.append(f"Preset {pid} has missing or duplicate variant id: {vid!r}")
                    continue
                seen_vids.add(vid)
                tag = v.get("tag")
                if not isinstance(tag, dict) or not str(tag.get("zh-CN") or "").strip() or not str(tag.get("en") or "").strip():
                    variant_errors.append(f"Preset {pid}@{vid} missing bilingual tag")
                if idx_v > 0:
                    non_default_variant_count += 1
                    if v.get("is_default"):
                        variant_errors.append(f"Preset {pid}@{vid} must have is_default=False")
                    expected_akey = f"{pid}@{vid}"
                    if v.get("audio_key") != expected_akey:
                        variant_errors.append(f"Preset {pid}@{vid} audio_key={v.get('audio_key')!r} != {expected_akey!r}")
                    if expected_akey not in PRESET_AUDIO_MANIFEST:
                        variant_errors.append(f"Preset variant {expected_akey} missing from PRESET_AUDIO_MANIFEST")

    all_recipes = iter_all_preset_variants(MUSICIAN_PRESETS)
    for p, pid, vid in all_recipes:
        label = pid if vid == "default" else f"{pid}@{vid}"
        name = p.get("name")
        if not isinstance(name, dict) or not str(name.get("zh-CN") or "").strip() or not str(name.get("en") or "").strip():
            preset_errors.append(f"Preset {label} missing bilingual name")
        if p.get("icon") not in _VALID_ICONS:
            preset_errors.append(f"Preset {label} invalid icon: {p.get('icon')}")
        if p.get("ensemble_id") not in ENSEMBLE_BY_ID:
            preset_errors.append(f"Preset {label} invalid ensemble_id: {p.get('ensemble_id')}")
        c_en = compile_musician_recipe(p, prompt_lang="en")
        c_zh = compile_musician_recipe(p, prompt_lang="zh-CN")
        if len(c_en["prompt_en"]) < 50 or len(c_zh["prompt_zh"]) < 35:
            preset_errors.append(f"Preset {label} compiled prompt too short")
        for w in validate_recipe_integrity(p):
            if w["severity"] == "error":
                preset_errors.append(f"Preset {label} conflict: {w['en']}")
            else:
                warnings.append(f"Preset {label}: {w['en']}")
        # V3/V4 Modular equivalence + structure-duration fit check
        mod = preset_to_modular(p)
        mc_en = compile_modular_composition(mod, prompt_lang="en")
        mc_zh = compile_modular_composition(mod, prompt_lang="zh-CN")
        if len(mc_en["prompt_en"]) < 50 or len(mc_zh["prompt_zh"]) < 35:
            modular_errors.append(f"Preset {label} modular compile prompt too short")
        po_old = c_en["engine_options"]
        po_mod = mc_en["engine_options"]
        if (
            po_mod.get("bpm") != po_old.get("bpm")
            or po_mod.get("keyscale") != po_old.get("keyscale")
            or po_mod.get("duration") != po_old.get("duration")
        ):
            modular_errors.append(f"Preset {label} modular metadata mismatch")
        sh = analyze_structure_duration_fit(mod)
        if sh["status"] != "ok":
            structure_errors.append(f"Preset {label} structure/duration mismatch: {sh['en']}")
    errors.extend(variant_errors)
    errors.extend(preset_errors)
    errors.extend(modular_errors)
    errors.extend(structure_errors)
    total_recipe_count = len(MUSICIAN_PRESETS) + non_default_variant_count
    checks.append({"name": f"{len(MUSICIAN_PRESETS)} Presets + {non_default_variant_count} Variants ({total_recipe_count} Recipes) Compilation, Icons & Zero Conflict Guard", "passed": len(preset_errors) == 0 and len(variant_errors) == 0})
    checks.append({"name": f"{total_recipe_count} Recipes V4 Modular Expansion & Structure-Duration Fit ({len(STRUCTURE_BLUEPRINTS)} Blueprints, {len(INSTRUMENT_FAMILIES)} Families, {len(STARTER_COMBOS)} Combos)", "passed": len(modular_errors) == 0 and len(structure_errors) == 0})

    score = max(0.0, round(100.0 - 15.0 * len(errors) - 1.0 * len(warnings), 1))
    return {
        "score": score,
        "passed": len(errors) == 0 and score >= 95.0,
        "instrument_option_count": inst_total,
        "ensemble_count": len(ENSEMBLE_KITS),
        "family_count": len(INSTRUMENT_FAMILIES),
        "blueprint_count": len(STRUCTURE_BLUEPRINTS),
        "starter_combo_count": len(STARTER_COMBOS),
        "motif_count": len(MUSICIAN_PALETTES["motifs"]),
        "mode_count": len(MUSICIAN_PALETTES["mode_flavors"]),
        "mixing_count": len(MUSICIAN_PALETTES["mixing_post"]),
        "preset_count": len(MUSICIAN_PRESETS),
        "variant_count": non_default_variant_count,
        "total_recipe_count": total_recipe_count,
        "checks": checks,
        "errors": errors,
        "warnings": warnings,
    }


def _extract_audio_metrics(audio_path: Path) -> dict[str, Any]:
    """Decode audio via ffmpeg (or wave) and compute waveform, spectral, dynamic & chroma MIR features."""
    if not audio_path.is_file() or audio_path.stat().st_size < 256:
        return {"valid": False, "error": "missing_or_empty"}

    sr = 24000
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
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
                **windows_no_window_kwargs(force=True),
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
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=30,
                **windows_no_window_kwargs(force=True),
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

    spectral_centroid_hz = 1200.0
    dynamic_swell_db = 0.0
    chroma_profile: list[float] = [round(1.0 / 12.0, 4)] * 12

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

        if channels == 2 and np.std(left) > 1e-6 and np.std(right) > 1e-6:
            corr = float(np.corrcoef(left, right)[0, 1])
            stereo_width = max(0.0, min(1.0, 1.0 - abs(corr)))
        else:
            corr = 1.0
            stereo_width = 0.0

        # Segment RMS (middle 60%, intro vs climax swell)
        n_m = len(mono)
        mid_rms = float(np.sqrt(np.mean(mono[int(0.2 * n_m) : int(0.8 * n_m)] ** 2))) if n_m > 10 else rms
        intro_rms = float(np.sqrt(np.mean(mono[int(0.05 * n_m) : int(0.35 * n_m)] ** 2))) if n_m > 20 else rms
        climax_rms = float(np.sqrt(np.mean(mono[int(0.50 * n_m) : int(0.85 * n_m)] ** 2))) if n_m > 20 else rms
        dynamic_swell_db = 20.0 * math.log10(max(climax_rms, 1e-6) / max(intro_rms, 1e-6))

        # Spectral bands + Spectral Centroid + 12-bin Pitch-Class Chromagram (evenly sampled across full track)
        win = 2048
        total_w = max(1, len(mono) // win)
        n_win = min(140, total_w)
        if total_w > n_win:
            w_idxs = np.linspace(0, total_w - 1, n_win, dtype=int)
            trimmed = np.stack([mono[int(i) * win : (int(i) + 1) * win] for i in w_idxs], axis=0)
        else:
            trimmed = mono[: n_win * win].reshape(n_win, win)
        hann = np.hanning(win).astype(np.float32)
        mag = np.abs(np.fft.rfft(trimmed * hann, axis=1))
        spec = mag ** 2
        freqs = np.fft.rfftfreq(win, d=1.0 / sr)
        low_e = float(np.sum(spec[:, (freqs >= 30) & (freqs < 250)]))
        mid_e = float(np.sum(spec[:, (freqs >= 250) & (freqs < 3000)]))
        high_e = float(np.sum(spec[:, (freqs >= 3000) & (freqs <= 11500)]))
        total_e = low_e + mid_e + high_e + 1e-12
        low_ratio = low_e / total_e
        mid_ratio = mid_e / total_e
        high_ratio = high_e / total_e

        mean_mag = np.mean(mag, axis=0)
        valid_f = (freqs >= 40) & (freqs <= 10000)
        spectral_centroid_hz = float(
            np.sum(freqs[valid_f] * mean_mag[valid_f]) / (np.sum(mean_mag[valid_f]) + 1e-9)
        )

        # 12-bin Pitch-Class Chroma (80 Hz - 2400 Hz)
        chroma = np.zeros(12, dtype=np.float64)
        mean_pow = np.mean(spec, axis=0)
        pitch_mask = (freqs >= 80.0) & (freqs <= 2400.0)
        p_freqs = freqs[pitch_mask]
        p_pows = mean_pow[pitch_mask]
        midi_vals = 69.0 + 12.0 * np.log2(p_freqs / 440.0)
        pcs = np.round(midi_vals).astype(int) % 12
        for pc, pw in zip(pcs, p_pows):
            chroma[pc] += float(pw)
        c_sum = float(np.sum(chroma)) + 1e-12
        chroma_profile = [round(float(x / c_sum), 4) for x in chroma]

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
        step = max(1, n_frames // 24000)
        sq_sum = peak = dc_sum = 0.0
        clipped = count = 0
        l_sum = r_sum = ll = rr = lr = 0.0
        for i in range(0, n_frames, step):
            l = samples_i16[i * channels] / 32768.0
            r = samples_i16[i * channels + (1 if channels > 1 else 0)] / 32768.0
            m = 0.5 * (l + r)
            al, ar = abs(l), abs(r)
            peak = max(peak, al, ar)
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
        # Pure-Python radix-2 FFT fallback so spectral bands & chroma remain accurate without numpy
        try:
            from .style_reverse import _rfft_mag_pow

            fft_n = 2048 if n_frames >= 2048 else (1024 if n_frames >= 1024 else 512)
            if n_frames >= fft_n:
                max_w = min(64, max(1, n_frames // fft_n))
                span = max(0, n_frames - fft_n)
                starts = [0] if max_w == 1 else [int(round(span * k / float(max_w - 1))) for k in range(max_w)]
                half_n = fft_n // 2 + 1
                acc_mag = [0.0] * half_n
                acc_pow = [0.0] * half_n
                for st_i in starts:
                    w_buf = [
                        0.5 * (
                            samples_i16[(st_i + j) * channels]
                            + samples_i16[(st_i + j) * channels + (1 if channels > 1 else 0)]
                        ) / 32768.0
                        for j in range(fft_n)
                    ]
                    mags, pows = _rfft_mag_pow(w_buf, fft_n)
                    for k in range(half_n):
                        acc_mag[k] += mags[k]
                        acc_pow[k] += pows[k]
                df = sr / float(fft_n)
                lo_e = mi_e = hi_e = cent_n = cent_d = 0.0
                ch_bins = [0.0] * 12
                for k in range(1, half_n):
                    freq = k * df
                    pw = acc_pow[k]
                    mg = acc_mag[k]
                    if 30.0 <= freq < 250.0:
                        lo_e += pw
                    elif 250.0 <= freq < 3000.0:
                        mi_e += pw
                    elif 3000.0 <= freq <= 11500.0:
                        hi_e += pw
                    if 40.0 <= freq <= 10000.0:
                        cent_n += freq * mg
                        cent_d += mg
                    if 80.0 <= freq <= 2400.0:
                        pc = int(round(69.0 + 12.0 * math.log2(freq / 440.0))) % 12
                        ch_bins[pc] += pw
                tot_e = lo_e + mi_e + hi_e
                if tot_e > 1e-12:
                    low_ratio = lo_e / tot_e
                    mid_ratio = mi_e / tot_e
                    high_ratio = hi_e / tot_e
                if cent_d > 1e-9:
                    spectral_centroid_hz = cent_n / cent_d
                c_tot = sum(ch_bins)
                if c_tot > 1e-12:
                    chroma_profile = [round(v / c_tot, 4) for v in ch_bins]
        except Exception:
            pass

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
        "dynamic_swell_db": round(dynamic_swell_db, 2),
        "clipped_ratio": round(clipped_ratio, 5),
        "dc_offset": round(dc_offset, 5),
        "stereo_corr": round(corr, 4),
        "stereo_width": round(stereo_width, 4),
        "spectral_low": round(low_ratio, 4),
        "spectral_mid": round(mid_ratio, 4),
        "spectral_high": round(high_ratio, 4),
        "spectral_centroid_hz": round(spectral_centroid_hz, 1),
        "onset_density_hz": round(onset_density, 2),
        "envelope_cv": round(env_cv, 3),
        "chroma": chroma_profile,
    }


def _scale_chroma_energy(chroma: list[float], keyscale: str, mode_flavor: str | None = None) -> float:
    """Return fraction of 12-bin chromagram energy lying inside the target diatonic or non-standard ethnic scale."""
    if not chroma or len(chroma) != 12 or not keyscale:
        return 0.6
    parts = _norm_key(keyscale).split(" ")
    root = _NOTE_TO_PC.get(parts[0])
    if root is None:
        return 0.6
    mf = str(mode_flavor or "").strip().lower()
    if mf and mf in MODE_SCALE_INTERVALS:
        intervals = MODE_SCALE_INTERVALS[mf]
    else:
        intervals = (0, 2, 3, 5, 7, 8, 10) if (len(parts) > 1 and "minor" in parts[1]) else (0, 2, 4, 5, 7, 9, 11)
    scale_pcs = {(root + iv) % 12 for iv in intervals}
    raw_energy = sum(chroma[pc] for pc in scale_pcs)
    return round(max(0.0, min(1.0, float(raw_energy))), 4)


def _tokenize_en(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9][a-z0-9\-']*", text.lower())
    return {w for w in words if len(w) >= 3 and w not in _STOPWORDS}


def _concept_overlap_score(expected_text: str, actual_caption: str) -> float:
    exp_low = expected_text.lower()
    act_low = actual_caption.lower()
    if not exp_low.strip() or not act_low.strip():
        return 0.5

    matched_clusters = 0
    total_clusters = 0
    for synonyms in _CONCEPT_SYNONYMS.values():
        if any(tok in exp_low for tok in synonyms):
            total_clusters += 1
            if any(tok in act_low for tok in synonyms):
                matched_clusters += 1

    exp_toks = _tokenize_en(expected_text)
    act_toks = _tokenize_en(actual_caption)
    direct_hits = len(exp_toks & act_toks)
    act_stems = {w[:4] for w in act_toks if len(w) >= 4}
    stem_hits = sum(1 for w in exp_toks if w in act_toks or (len(w) >= 4 and w[:4] in act_stems))

    cluster_ratio = (matched_clusters / total_clusters) if total_clusters > 0 else 0.0
    token_ratio = min(1.0, stem_hits / max(1, min(len(exp_toks), 6)))
    if total_clusters > 0:
        return min(1.0, 0.55 * cluster_ratio + 0.45 * token_ratio + (0.1 if direct_hits >= 2 else 0.0))
    return min(1.0, token_ratio)


_ABC_HEADER_PREFIX_RE = re.compile(r"^[A-Za-z+]:")
_ABC_PITCH_TOKEN_RE = re.compile(r"[\^=_]?[A-Ga-g][,']*")
_ABC_MULTIBAR_REST_RE = re.compile(r"Z(\d+)")
_ABC_QUOTED_STR_RE = re.compile(r'"([^"]+)"')
_ABC_CHORD_SYM_RE = re.compile(
    r"^[A-Ga-g](?:[#b♯♭])?(?:(?:maj|min|dim|aug|sus|add|m|M|dom|alt|no|\+|-|°|ø|\d|[#b♯♭]\d)*)(?:/[A-Ga-g][#b♯♭]?)?$"
)
_ABC_BAR_SPLIT_RE = re.compile(r":?\|(?:\||\]|:)?|:\|")
_ABC_BAR_EVENT_RE = re.compile(
    r"\[([^\[\]]+)\](\d*(?:/\d*)?)"
    r"|[\^=_]?([A-Ga-g])[,']*(\d*(?:/\d*)?)"
    r"|([zx])(\d*(?:/\d*)?)"
)
_DRONE_AMBIENT_EXEMPT_TERMS: tuple[str, ...] = (
    "ambient",
    "drone",
    "ritual",
    "skaldic",
    "zen",
    "drumless",
)


def _clean_abc_body_line(line: str) -> str:
    """Strip comments, quoted chord symbols, inline fields, and decorations from an ABC body line."""
    s = line.split("%", 1)[0]
    s = re.sub(r'"[^"]*"', " ", s)
    s = re.sub(r"\[[A-Za-z]:[^\]]*\]", " ", s)
    s = re.sub(r"![^!]*!|\+[^+]*\+", " ", s)
    return s


def _parse_abc_dur_units(dur_str: str) -> float:
    """Parse an ABC duration multiplier like '4', '12', '/2', '/', '3/2' in unit ticks."""
    if not dur_str:
        return 1.0
    if "/" in dur_str:
        parts = dur_str.split("/", 1)
        num = float(parts[0]) if parts[0] else 1.0
        den = float(parts[1]) if parts[1] else 2.0
        return num / max(den, 1e-6)
    try:
        return float(dur_str)
    except ValueError:
        return 1.0


def _extract_abc_chord_symbols(selected_lines: list[str]) -> list[str]:
    """Extract quoted chord symbols from ABC body lines before chord stripping.

    Excludes comments, voice header directives (``V: ... name="..." snm="..."``),
    inline ``[V:...]`` fields, and non-chord text annotations.
    """
    chords: list[str] = []
    for raw_line in selected_lines:
        line = raw_line.split("%", 1)[0]
        stripped = line.strip()
        if not stripped or stripped.startswith("V:") or _ABC_HEADER_PREFIX_RE.match(stripped):
            continue
        # Remove inline fields like [V: Ins name="..."] or [K:Dm] before matching chord quotes
        no_inline = re.sub(r"\[[A-Za-z]:[^\]]*\]", " ", line)
        no_meta_attr = re.sub(r'\b(?:name|snm|subname)\s*=\s*"[^"]*"', " ", no_inline, flags=re.IGNORECASE)
        for m in _ABC_QUOTED_STR_RE.finditer(no_meta_attr):
            sym = m.group(1).strip()
            if sym and _ABC_CHORD_SYM_RE.match(sym):
                chords.append(sym)
    return chords


def _extract_abc_context_flags(context: dict[str, Any] | None) -> tuple[str, bool, bool]:
    """Return (creation_mode, loop_mode, is_drone_or_ambient_exempt) from optional recipe context."""
    if not isinstance(context, dict):
        return "", False, False
    creation_mode = str(context.get("creation_mode") or context.get("mode") or "").strip().lower()
    loop_mode = bool(context.get("loop_mode", False))

    parts: list[str] = []

    def _walk(val: Any) -> None:
        if isinstance(val, str):
            if val.strip():
                parts.append(val)
        elif isinstance(val, dict):
            for v in val.values():
                _walk(v)
        elif isinstance(val, (list, tuple, set)):
            for item in val:
                _walk(item)

    for key in (
        "id",
        "category",
        "genre_key",
        "ensemble_id",
        "mode_flavor",
        "name",
        "style",
        "emotion",
        "atmosphere",
        "mixing_post",
        "instruments",
        "prompt",
        "tags",
    ):
        if key in context:
            _walk(context.get(key))

    blob = " ".join(parts).lower()
    is_exempt = any(term in blob for term in _DRONE_AMBIENT_EXEMPT_TERMS)
    return creation_mode, loop_mode, is_exempt


def _normalize_abc_voice_id(raw_rest: str) -> str:
    tok = raw_rest.strip().split()[0].lower() if raw_rest.strip() else ""
    if tok in ("ins", "inst", "inst.", "instrumental"):
        return "ins"
    if tok in ("vocal", "voc", "voice"):
        return "vocal"
    return tok


def analyze_abc_melody_health(
    score_abc: str | None,
    *,
    instrumental: bool = True,
    context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Detect collapsed ABC melodies (hard defect) and advisory WARNING-only anti-monotony patterns."""
    raw = str(score_abc or "")
    if not raw.strip():
        return {
            "checked": False,
            "collapsed": False,
            "reason": None,
            "reasons": [],
            "total_notes": 0,
            "note_count": 0,
            "unique_pitches": 0,
            "unique_pitch_classes": 0,
            "consecutive_repeat_ratio": 0.0,
            "max_same_pitch_run": 0,
            "bar_count": 0,
            "chord_count": 0,
            "unique_chords": 0,
            "dominant_chord_ratio": 0.0,
            "unique_bar_ratio": 0.0,
            "dead_air_rest_ratio": 0.0,
            "max_2bar_loop_repeats": 0,
            "warnings": [],
            "monotony_penalty": 0.0,
        }

    lines = raw.replace("\r\n", "\n").replace("\r", "\n").splitlines()
    has_k_header = any(ln.strip().startswith("K:") for ln in lines)
    in_body = not has_k_header
    current_voice: str | None = None
    has_body_voices = False
    voice_lines: dict[str, list[str]] = {}
    unscoped_lines: list[str] = []

    for raw_line in lines:
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("%"):
            continue
        if not in_body:
            if stripped.startswith("K:"):
                in_body = True
            continue
        if stripped.startswith("V:"):
            has_body_voices = True
            current_voice = _normalize_abc_voice_id(stripped[2:])
            voice_lines.setdefault(current_voice, [])
            continue
        if _ABC_HEADER_PREFIX_RE.match(stripped):
            # Ignore inline header/lyric lines (X:, T:, M:, L:, Q:, K:, w:, +:, etc.)
            continue
        if current_voice is not None:
            voice_lines.setdefault(current_voice, []).append(raw_line)
        else:
            unscoped_lines.append(raw_line)

    def _extract_lines_notes(selected: list[str]) -> tuple[list[str], int]:
        cleaned = [_clean_abc_body_line(ln) for ln in selected]
        body = "\n".join(cleaned)
        bars = body.count("|") + sum(
            max(0, int(m.group(1)) - 1) for m in _ABC_MULTIBAR_REST_RE.finditer(body)
        )
        notes_found = _ABC_PITCH_TOKEN_RE.findall(body)
        return notes_found, bars

    all_body_lines = list(unscoped_lines)
    for v_list in voice_lines.values():
        all_body_lines.extend(v_list)

    if instrumental:
        if "ins" in voice_lines and voice_lines["ins"]:
            chosen_lines = voice_lines["ins"]
        elif not has_body_voices:
            chosen_lines = unscoped_lines
        else:
            chosen_lines = all_body_lines
        notes, bar_count = _extract_lines_notes(chosen_lines)
    else:
        vocal_lines = voice_lines.get("vocal") or []
        ins_lines = voice_lines.get("ins") or []
        if vocal_lines:
            v_notes, v_bars = _extract_lines_notes(vocal_lines)
            if v_notes:
                chosen_lines = vocal_lines
                notes, bar_count = v_notes, v_bars
            elif ins_lines:
                i_notes, i_bars = _extract_lines_notes(ins_lines)
                if i_notes:
                    chosen_lines = ins_lines
                    notes, bar_count = i_notes, i_bars
                else:
                    chosen_lines = vocal_lines
                    notes, bar_count = v_notes, max(v_bars, i_bars)
            else:
                chosen_lines = vocal_lines
                notes, bar_count = v_notes, v_bars
        elif ins_lines:
            chosen_lines = ins_lines
            notes, bar_count = _extract_lines_notes(ins_lines)
        elif not has_body_voices:
            chosen_lines = unscoped_lines
            notes, bar_count = _extract_lines_notes(unscoped_lines)
        else:
            chosen_lines = all_body_lines
            notes, bar_count = _extract_lines_notes(all_body_lines)

    total_notes = len(notes)
    unique_pitches = len(set(notes))
    unique_pitch_classes = len({re.sub(r"[,']", "", n).lower() for n in notes})

    if total_notes >= 2:
        repeats = sum(1 for i in range(1, total_notes) if notes[i] == notes[i - 1])
        consecutive_repeat_ratio = round(repeats / float(total_notes - 1), 4)
    else:
        consecutive_repeat_ratio = 0.0

    max_same_pitch_run = 0
    if notes:
        cur_run = 1
        max_same_pitch_run = 1
        for i in range(1, total_notes):
            if notes[i] == notes[i - 1]:
                cur_run += 1
                if cur_run > max_same_pitch_run:
                    max_same_pitch_run = cur_run
            else:
                cur_run = 1

    collapsed = False
    reason: str | None = None
    if bar_count >= 4 and total_notes == 0:
        collapsed = True
        reason = "empty_melody_voice"
    elif total_notes >= 16 and (
        unique_pitch_classes <= 2
        or (unique_pitch_classes <= 3 and (unique_pitches <= 3 or consecutive_repeat_ratio >= 0.45))
    ):
        collapsed = True
        reason = "low_pitch_diversity"
    elif total_notes >= 16 and consecutive_repeat_ratio >= 0.72 and max_same_pitch_run >= 12:
        collapsed = True
        reason = "monotone_chug_collapse"

    # ---- V8.6 WARNING-only Anti-Monotony Diagnostics (NEVER sets collapsed=True) ----
    # Parse quoted chords BEFORE _clean_abc_body_line() strips "..."
    chords = _extract_abc_chord_symbols(chosen_lines)
    if not chords:
        chords = _extract_abc_chord_symbols(all_body_lines)
    chord_count = len(chords)
    unique_chords = len(set(chords))
    dominant_chord = ""
    dominant_chord_ratio = 0.0
    if chord_count > 0:
        chord_counts: dict[str, int] = {}
        for ch in chords:
            chord_counts[ch] = chord_counts.get(ch, 0) + 1
        dominant_chord, dom_cnt = max(chord_counts.items(), key=lambda kv: kv[1])
        dominant_chord_ratio = round(dom_cnt / float(chord_count), 4)

    # Split melody voice bars and ignore trailing Z empty bars
    cleaned_body = "\n".join(_clean_abc_body_line(ln) for ln in chosen_lines)
    raw_bar_segments = [seg.strip() for seg in _ABC_BAR_SPLIT_RE.split(cleaned_body)]
    raw_bar_segments = [seg for seg in raw_bar_segments if seg]
    while raw_bar_segments and re.fullmatch(r"Z\d*", raw_bar_segments[-1]):
        raw_bar_segments.pop()

    melody_bars: list[str] = []
    dead_air_bars = 0
    for seg in raw_bar_segments:
        m_z = re.fullmatch(r"Z(\d*)", seg)
        if m_z:
            n_z = max(1, int(m_z.group(1)) if m_z.group(1) else 1)
            for _ in range(n_z):
                melody_bars.append("Z")
                dead_air_bars += 1
            continue
        norm_bar = re.sub(r"[\s()]+", "", seg)
        if not norm_bar:
            continue
        melody_bars.append(norm_bar)
        note_ticks = 0.0
        rest_ticks = 0.0
        for ev in _ABC_BAR_EVENT_RE.finditer(seg):
            if ev.group(1):
                note_ticks += _parse_abc_dur_units(ev.group(2) or "")
            elif ev.group(3):
                note_ticks += _parse_abc_dur_units(ev.group(4) or "")
            elif ev.group(5):
                rest_ticks += _parse_abc_dur_units(ev.group(6) or "")
        total_bar_ticks = note_ticks + rest_ticks
        if total_bar_ticks > 0.0 and (rest_ticks / total_bar_ticks) >= 0.5:
            dead_air_bars += 1

    eff_bar_count = len(melody_bars)
    unique_bar_ratio = round(len(set(melody_bars)) / float(eff_bar_count), 4) if eff_bar_count > 0 else 0.0
    dead_air_rest_ratio = round(dead_air_bars / float(eff_bar_count), 4) if eff_bar_count > 0 else 0.0

    # Non-overlapping occurrences of any identical normalized 2-bar melody cell
    max_2bar_loop_repeats = 0
    if eff_bar_count >= 2:
        pair_counts: dict[tuple[str, str], int] = {}
        pair_last_end: dict[tuple[str, str], int] = {}
        for idx in range(eff_bar_count - 1):
            cell = (melody_bars[idx], melody_bars[idx + 1])
            if idx >= pair_last_end.get(cell, 0):
                cnt = pair_counts.get(cell, 0) + 1
                pair_counts[cell] = cnt
                pair_last_end[cell] = idx + 2
                if cnt > max_2bar_loop_repeats:
                    max_2bar_loop_repeats = cnt

    creation_mode, loop_mode, is_drone_or_ambient_exempt = _extract_abc_context_flags(context)
    warnings: list[str] = []
    monotony_penalty = 0.0

    if creation_mode != "sfx" and not is_drone_or_ambient_exempt and instrumental and eff_bar_count >= 12 and not collapsed:
        raw_penalty = 0.0
        if (
            chord_count >= 12
            and unique_chords <= 1
            and dominant_chord_ratio >= 0.95
        ):
            raw_penalty += 2.5
            warnings.append(
                f"ABC single_chord_stasis: {chord_count} chord markings locked on '{dominant_chord}' "
                f"({dominant_chord_ratio * 100:.0f}% dominant chord stasis)."
            )

        div_thresh = 0.25 if loop_mode else 0.35
        if unique_bar_ratio < div_thresh:
            raw_penalty += 2.0
            warnings.append(
                f"ABC low_bar_diversity: only {len(set(melody_bars))}/{eff_bar_count} unique melody bars "
                f"({unique_bar_ratio * 100:.1f}% < {div_thresh * 100:.0f}%)."
            )

        if dead_air_rest_ratio > 0.25:
            raw_penalty += 2.0
            warnings.append(
                f"ABC excessive_rest_bars: {dead_air_bars}/{eff_bar_count} bars "
                f"({dead_air_rest_ratio * 100:.1f}% > 25%) contain >=50% rest/dead-air."
            )

        loop_thresh = 6 if loop_mode else 4
        if max_2bar_loop_repeats >= loop_thresh:
            raw_penalty += 2.0
            warnings.append(
                f"ABC copy_paste_2bar_loop: identical 2-bar melody cell repeats {max_2bar_loop_repeats} times "
                f"(threshold >= {loop_thresh})."
            )

        monotony_penalty = round(min(6.0, raw_penalty), 1)

    return {
        "checked": True,
        "collapsed": collapsed,
        "reason": reason,
        "reasons": [reason] if reason else [],
        "total_notes": total_notes,
        "note_count": total_notes,
        "unique_pitches": unique_pitches,
        "unique_pitch_classes": unique_pitch_classes,
        "consecutive_repeat_ratio": consecutive_repeat_ratio,
        "max_same_pitch_run": max_same_pitch_run,
        "bar_count": eff_bar_count,
        "chord_count": chord_count,
        "unique_chords": unique_chords,
        "dominant_chord_ratio": dominant_chord_ratio,
        "unique_bar_ratio": unique_bar_ratio,
        "dead_air_rest_ratio": dead_air_rest_ratio,
        "max_2bar_loop_repeats": max_2bar_loop_repeats,
        "warnings": warnings,
        "monotony_penalty": monotony_penalty,
    }


def evaluate_track(
    recipe: dict[str, Any],
    audio_path: Path,
    meta: dict[str, Any],
    *,
    models_dir: Path | None = None,
) -> dict[str, Any]:
    """Score a generated track against its MusicianRecipe on a transparent 100-point rubric."""
    audio = _extract_audio_metrics(audio_path)
    plan = meta.get("plan") or {}
    profile = recipe.get("expected_profile") or {}
    expected = dict(profile)
    issues: list[str] = []
    warnings: list[str] = []
    fatal_issues: list[str] = []
    remediations: list[dict[str, str]] = []
    instrumental = bool(recipe.get("instrumental", True))

    purity_profile = infer_purity_profile(recipe)
    analyzer_domain = infer_analyzer_domain(recipe, purity_profile=purity_profile)
    is_strict_mono_chip = purity_profile in ("nes-2a03-pure", "gameboy-dmg-pure")
    if is_strict_mono_chip:
        # Fix stereo_wide=True mono-penalty bug: dry mono NES 2A03 / DMG hardware receives full stereo score
        expected["stereo_wide"] = False

    # Load ABC score text (from meta or sidecar score_path) for melody collapse & anti-monotony check
    raw_score_abc = str(meta.get("score_abc") or "")
    if not raw_score_abc.strip() and meta.get("score_path"):
        try:
            sp = Path(str(meta["score_path"])).expanduser()
            if sp.is_file():
                raw_score_abc = sp.read_text(encoding="utf-8", errors="replace")
        except Exception:
            raw_score_abc = ""
    abc_health = analyze_abc_melody_health(raw_score_abc, instrumental=instrumental, context=recipe)

    # ---- A. Plan & Hard-Parameter Adherence (30 pts) ----
    req_bpm = recipe.get("bpm")
    plan_bpm = plan.get("bpm")
    try:
        plan_bpm_f = float(plan_bpm) if plan_bpm not in (None, "") else None
    except Exception:
        plan_bpm_f = None

    if req_bpm is not None and plan_bpm_f is not None:
        diff = abs(plan_bpm_f - float(req_bpm))
        s_bpm = 10.0 if diff <= 1.0 else (8.0 if diff <= 3.0 else (5.0 if diff <= 6.0 else 1.0))
        if diff > 6.0:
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

    raw_target_dur = recipe.get("duration") if recipe.get("duration") not in (None, "") else plan.get("duration")
    actual_dur = float(audio.get("duration_seconds") or meta.get("duration_seconds") or 0.0)
    if raw_target_dur not in (None, ""):
        target_dur: float | None = float(raw_target_dur)
        dur_err = abs(actual_dur - target_dur)
        tol_full = max(2.5, target_dur * 0.04)
        tol_good = max(4.5, target_dur * 0.08)
        tol_warn = max(7.0, target_dur * 0.14)
        if dur_err <= tol_full:
            s_dur = 8.0
        elif dur_err <= tol_good:
            s_dur = 6.5
        elif dur_err <= tol_warn:
            s_dur = 4.0
            issues.append(f"Duration drift: target {target_dur}s, actual {actual_dur:.1f}s")
        else:
            s_dur = 1.0
            issues.append(f"Large duration drift: target {target_dur}s, actual {actual_dur:.1f}s")
    else:
        target_dur = None
        # Neutral measured-only duration score when no planned target duration was supplied
        s_dur = 6.0 if actual_dur > 0.0 else 0.0

    score_plan = round(s_bpm + s_key + s_meter + s_dur, 1)

    # Targeted Penalty 1: ABC Melody Collapse (-12.0 pts from plan_adherence; HARD FATAL defect)
    if abc_health["collapsed"]:
        score_plan = round(max(0.0, score_plan - 12.0), 1)
        collapse_msg = (
            f"ABC melody collapse ({abc_health['reason']}): "
            f"{abc_health['unique_pitch_classes']} pitch classes, "
            f"{round(abc_health['consecutive_repeat_ratio'] * 100)}% repeats "
            f"across {abc_health['total_notes']} notes."
        )
        issues.append(collapse_msg)
        fatal_issues.append(collapse_msg)
    elif abc_health.get("warnings") or float(abc_health.get("monotony_penalty") or 0.0) > 0.0:
        # Advisory WARNING-only Anti-Monotony deduction (capped <= 6.0 pts; NEVER fatal!)
        mon_pen = min(6.0, max(0.0, float(abc_health.get("monotony_penalty") or 0.0)))
        if mon_pen > 0.0:
            score_plan = round(max(0.0, score_plan - mon_pen), 1)
        abc_warns = list(abc_health.get("warnings") or [])
        warnings.extend(abc_warns)
        if any(("single_chord_stasis" in w or "low_bar_diversity" in w) for w in abc_warns):
            remediations.append(
                {
                    "id": "reroll_chord_anchor",
                    "action": "reroll_chord_anchor",
                    "severity": "warning",
                    "label_en": "Add chord progression / melodic variation via Score Edit or Retake",
                    "label_zh": "通过乐谱编辑或局部重录增加和声走向与旋律变化",
                }
            )

    # Targeted Penalty 4: Modal Fit Diagnostic (-2.0 pts if tonal center is weak on >= 15s tracks)
    scale_chroma = _scale_chroma_energy(
        audio.get("chroma") or [],
        str(recipe.get("keyscale") or ""),
        mode_flavor=recipe.get("mode_flavor"),
    )
    expected_mode = str(recipe.get("mode_flavor") or "").strip() or None
    modal_sce: float | None = scale_chroma if (audio.get("valid") and bool(recipe.get("keyscale"))) else None
    modal_status = "unchecked"
    if modal_sce is not None:
        if modal_sce < 0.35 and actual_dur >= 15.0:
            modal_status = "weak_tonal_center"
            score_plan = round(max(0.0, score_plan - 2.0), 1)
            issues.append(
                f"Weak tonal center: scale chroma energy {modal_sce:.2f} (< 0.35) for {recipe.get('keyscale')}."
            )
        else:
            modal_status = "ok"

    # ---- B. Audio Technical & Mastering Fidelity (25 pts) ----
    if not audio.get("valid"):
        score_tech = 0.0
        issues.append(f"Audio decode error: {audio.get('error')}")
    else:
        min_channels = 1 if is_strict_mono_chip else 2
        s_valid = 5.0 if audio["channels"] >= min_channels and audio["sample_rate"] >= 44100 else 3.0
        rms_db = audio["rms_dbfs"]
        min_rms = -31.0 if expected.get("energy") == "low" else -26.0
        s_rms = 7.0 if min_rms <= rms_db <= -6.5 else (5.0 if min_rms - 5.0 <= rms_db <= -4.5 else 2.0)
        clip = audio["clipped_ratio"]
        s_clip = 6.0 if clip <= 0.002 else (4.5 if clip <= 0.01 else 1.5)
        crest = audio["crest_db"]
        s_crest = 4.0 if 5.5 <= crest <= 24.5 else 2.0
        s_clean = 3.0 if (audio["dc_offset"] < 0.02 and audio["mid_rms_dbfs"] > -40.0) else 1.0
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
    motif_en = str((recipe.get("motif") or {}).get("en") or "") if isinstance(recipe.get("motif"), dict) else ""
    mood_atmo_mix = " ".join(
        [
            motif_en,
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

    plan_lang = str(plan.get("language") or "").strip().lower()
    req_lang = str(recipe.get("language") or "").strip().lower()
    if instrumental:
        s_lang = 4.0 if plan_lang in ("", "zxx", "unknown", "none") else 1.5
    else:
        s_lang = 4.0 if (req_lang and plan_lang.startswith(req_lang[:2])) else (3.0 if plan_lang not in ("", "zxx", "unknown") else 1.0)

    score_semantic = round(s_style + s_inst + s_mood + s_lang, 1)

    category = str(recipe.get("category") or "").strip().lower()
    ensemble_id = str(recipe.get("ensemble_id") or "").strip().lower()
    recipe_blob = " ".join(
        [
            str(recipe.get("id") or ""),
            style_en,
            inst_text,
            mood_atmo_mix,
        ]
    ).lower()

    # Targeted Penalty 3: ONNX Audio-Level Genre & Vocal Consistency Audit (up to -10.0 pts)
    tag_res: dict[str, Any] | None = None
    onnx_audit: dict[str, Any] = {
        "checked": False,
        "engine": "skipped",
        "genres": [],
        "has_vocals": None,
        "vocal_confidence": None,
        "mismatch": None,
    }
    if audio.get("valid") and actual_dur >= 12.0:
        try:
            import inspect
            from .audio_tagger import get_tagger_status, tag_audio_instruments

            tagger_status = get_tagger_status(models_dir)
            if tagger_status.get("onnx_ready") and tagger_status.get("runtime_ready"):
                mir_stub = {
                    "metrics": {
                        "stereo_width": audio.get("stereo_width", 0.2),
                        "spectral_centroid_hz": audio.get("spectral_centroid_hz", 1500.0),
                        "rms_dbfs": audio.get("rms_dbfs", -16.0),
                        "crest_factor_db": audio.get("crest_db", 12.0),
                        "onset_density_hz": audio.get("onset_density_hz", 2.0),
                        "low_band_ratio": audio.get("spectral_low", 0.35),
                        "mid_band_ratio": audio.get("spectral_mid", 0.50),
                        "high_band_ratio": audio.get("spectral_high", 0.15),
                        "dynamic_swell_db": audio.get("dynamic_swell_db", 0.0),
                    },
                    "descriptors": {
                        "rhythm": (
                            "ambient"
                            if (not bool(expected.get("percussive", True)) and float(audio.get("onset_density_hz") or 0.0) < 1.2)
                            else "driving"
                        ),
                    },
                }
                tag_kwargs: dict[str, Any] = {"models_dir": models_dir}
                try:
                    if "require_onnx" in inspect.signature(tag_audio_instruments).parameters:
                        tag_kwargs["require_onnx"] = False
                except (TypeError, ValueError):
                    pass
                tagger = tag_audio_instruments(audio_path, mir_stub, **tag_kwargs)
                if isinstance(tagger, dict):
                    tag_res = tagger
                if isinstance(tagger, dict) and tagger.get("engine") == "onnx-panns":
                    raw_genres = tagger.get("genres") or []
                    genre_keys: list[str] = []
                    genre_scores: dict[str, float] = {}
                    for g in raw_genres:
                        if not isinstance(g, dict):
                            continue
                        gk = str(g.get("key") or g.get("name") or "").strip().lower()
                        if not gk:
                            continue
                        genre_keys.append(gk)
                        genre_scores[gk] = float(g.get("confidence") or 0.0)
                    top2_genres = genre_keys[:2]
                    vocals = tagger.get("vocals") or {}
                    has_vocals = bool(vocals.get("has_vocals"))
                    vocal_conf = float(vocals.get("confidence") or 0.0)
                    mismatch: str | None = None
                    onnx_deduction = 0.0

                    # Check A: Retro 8-Bit Chiptune Dubstep/EDM Drift or Non-Game/Chip Genre Drift
                    if category == "game-retro" or ensemble_id == "nes-2a03-chip":
                        retro_ok_genres = {"video-game", "electronic", "rock", "techno", "metal", "soundtrack"}
                        if genre_scores.get("dubstep", 0.0) >= 0.14 and "video-game" not in top2_genres:
                            onnx_deduction += 8.0
                            mismatch = "retro_chip_dubstep_drift"
                            issues.append(
                                "ONNX audio audit: retro 8-bit track drifted into heavy electronic/dubstep instead of video-game chiptune."
                            )
                        elif genre_keys and not (set(genre_keys) & retro_ok_genres):
                            onnx_deduction += 6.0
                            mismatch = "retro_chip_genre_drift"
                            issues.append(
                                "ONNX audio audit: retro 8-bit track lacks video-game/electronic/rock chiptune signal."
                            )

                    # Check B: Pure Acoustic Folk / Classical Electronic Hallucination
                    if (
                        ensemble_id in ("nordic-world-folk", "guofeng-folk-ensemble", "symphony-orchestra")
                        and not any(tok in recipe_blob for tok in ("synth", "electronic", "edm", "cyber"))
                    ):
                        electronic_top = {"electronic", "techno", "house", "dubstep", "edm", "trance"}
                        acoustic_ok = {"folk", "traditional", "classical", "asian", "country", "soundtrack", "acoustic"}
                        if (
                            top2_genres
                            and top2_genres[0] in electronic_top
                            and genre_scores.get(top2_genres[0], 0.0) >= 0.20
                            and not (set(genre_keys) & acoustic_ok)
                        ):
                            onnx_deduction += 8.0
                            if mismatch is None:
                                mismatch = "acoustic_electronic_drift"
                            issues.append(
                                "ONNX audio audit: acoustic/folk track drifted into electronic/EDM."
                            )

                    # Check C: Vocal Presence vs Instrumental Contract
                    if not instrumental and not has_vocals and vocal_conf < 0.10:
                        onnx_deduction += 6.0
                        if mismatch is None:
                            mismatch = "missing_vocals"
                        issues.append(
                            "ONNX audio audit: vocal track shows near-zero singing vocal presence."
                        )
                    elif instrumental and has_vocals and vocal_conf >= 0.28:
                        onnx_deduction += 6.0
                        if mismatch is None:
                            mismatch = "unwanted_vocals"
                        issues.append(
                            "ONNX audio audit: instrumental track contains strong unintended vocals."
                        )

                    if onnx_deduction > 0.0:
                        score_semantic = round(max(0.0, score_semantic - min(12.0, onnx_deduction)), 1)

                    onnx_audit = {
                        "checked": True,
                        "engine": "onnx-panns",
                        "genres": genre_keys[:6],
                        "has_vocals": has_vocals,
                        "vocal_confidence": round(vocal_conf, 3),
                        "mismatch": mismatch,
                    }
        except Exception:
            pass

    # ---- D. Acoustic Profile Alignment (20 pts) ----
    spec_low = 0.0
    spec_mid = 0.0
    spec_high = 0.0
    spectral_band_status = "ok"
    if not audio.get("valid"):
        score_acoustic = 0.0
    else:
        spec_low, spec_mid, spec_high = (
            float(audio["spectral_low"]),
            float(audio["spectral_mid"]),
            float(audio["spectral_high"]),
        )
        s_spec = 7.0 if (spec_mid >= 0.12 and spec_low <= 0.88 and spec_high <= 0.55) else (5.0 if spec_mid >= 0.06 else 2.5)

        # Targeted Penalty 2: Genre-Aware Spectral Sub-Bass Bloat (-4.5 pts on melody-first game/chip tracks)
        is_retro_chip = category == "game-retro" or ensemble_id in ("nes-2a03-chip", "snes-16bit-rpg")
        has_bass_heavy_exclusions = (
            ensemble_id == "analog-synth-rig"
            or any(
                kw in recipe_blob
                for kw in (
                    "dark-synth",
                    "dark synth",
                    "cyberpunk",
                    "cyber-stealth",
                    "tactical",
                    "sub-bass",
                    "ambient",
                    "industrial",
                    "synthwave",
                    "funk",
                    "acid-jazz",
                    "slap bass",
                    "edm",
                    "hip-hop",
                    "r&b",
                )
            )
        )
        is_melody_first_game_chip = is_retro_chip or (
            (category == "game-bgm" or any(kw in recipe_blob for kw in ("8-bit", "chiptune", "jrpg")))
            and not has_bass_heavy_exclusions
        )
        if is_melody_first_game_chip and spec_low >= 0.69 and spec_mid <= 0.245:
            s_spec = max(0.0, s_spec - 4.5)
            spectral_band_status = "sub_bass_bloat"
            issues.append(
                f"Spectral sub-bass bloat (low={spec_low * 100:.1f}%, mid={spec_mid * 100:.1f}%): lead melody register is recessed."
            )

        sw = audio["stereo_width"]
        if expected.get("stereo_wide", True):
            s_stereo = 6.0 if sw >= 0.04 else (4.5 if sw >= 0.015 else 3.0)
        else:
            s_stereo = 6.0 if sw <= 0.65 else 5.0

        od = audio["onset_density_hz"]
        percussive = bool(expected.get("percussive", True))
        if percussive:
            s_rhythm = 7.0 if od >= 0.55 else (5.5 if od >= 0.25 else 3.5)
        else:
            s_rhythm = 7.0 if od <= 3.5 else (5.5 if od <= 4.5 else 4.0)

        score_acoustic = round(s_spec + s_stereo + s_rhythm, 1)

    # ---- E. Domain 2 Pluggable Dispatch: ChiptuneHardwareAnalyzer Purity Gate ----
    hardware_purity: dict[str, Any] | None = None
    if audio.get("valid") and (
        analyzer_domain == "chiptune_hardware"
        or purity_profile in ("nes-2a03-pure", "gameboy-dmg-pure", "retro-chip-hybrid", "acoustic-pure")
    ):
        prompt_en = str(
            meta.get("prompt")
            or plan_caption
            or " ".join(p for p in (style_en, inst_text, mood_atmo_mix) if p)
        ).strip()
        drum_mode_hint = str(
            meta.get("nes_drum_mode")
            or recipe.get("nes_drum_mode")
            or recipe.get("drum_mode")
            or ""
        ).strip().lower()
        is_drumless_chip = (
            drum_mode_hint == "none"
            or not bool(expected.get("percussive", True))
            or any(tok in recipe_blob for tok in ("no drums", "drumless", "no percussion", "without drums"))
        )
        hardware_purity = evaluate_chiptune_hardware(
            audio_path,
            prompt=prompt_en,
            purity_profile=purity_profile,
            expect_percussion=(not is_drumless_chip),
            onnx_watch=(tag_res.get("watch_scores") if isinstance(tag_res, dict) else None),
        )
        for w in hardware_purity.get("warnings") or []:
            if w not in warnings:
                warnings.append(w)
        for f in hardware_purity.get("fatal_issues") or []:
            if f not in fatal_issues:
                fatal_issues.append(f)
            if f not in issues:
                issues.append(f)
        seen_rem_ids = {r.get("id") for r in remediations}
        for rem in hardware_purity.get("remediations") or []:
            if isinstance(rem, dict) and rem.get("id") not in seen_rem_ids:
                remediations.append(rem)
                seen_rem_ids.add(rem.get("id"))
        if hardware_purity.get("severity") == "fatal":
            hp_deficit = max(0.0, 100.0 - float(hardware_purity.get("total_score", 0.0)))
            ac_pen = round(min(6.0, max(2.0, hp_deficit * 0.12)), 1)
            sem_pen = round(min(4.0, max(1.0, hp_deficit * 0.08)), 1)
            score_acoustic = round(max(0.0, score_acoustic - ac_pen), 1)
            score_semantic = round(max(0.0, score_semantic - sem_pen), 1)

    total = round(min(100.0, max(0.0, score_plan + score_tech + score_semantic + score_acoustic)), 1)
    grade = "S" if total >= 95 else ("A" if total >= 90 else ("B" if total >= 80 else "C"))
    passed = total >= 90.0

    # Two-Tier Severity Hard-Veto Ceiling: ONLY true hard defects (fatal_issues) cap score/grade
    if fatal_issues:
        passed = False
        total = round(min(total, 79.9), 1)
        grade = "C"

    detected_modal_mode: str | None = None
    modal_in_scale_pct: float | None = None
    modal_lift_pct: float | None = None
    if audio.get("valid") and isinstance(audio.get("chroma"), list) and len(audio["chroma"]) == 12:
        try:
            from .style_reverse import analyze_modal_scale_profile

            k_src = str(plan.get("keyscale") or recipe.get("keyscale") or "").strip()
            k_parts = k_src.split()
            k_root = k_parts[0] if k_parts else "C"
            k_scale = "minor" if "minor" in k_src.lower() else "major"
            mp = analyze_modal_scale_profile(audio["chroma"], k_root, k_scale)
            detected_modal_mode = mp.get("primary_mode")
            modal_in_scale_pct = mp.get("in_scale_pct")
            modal_lift_pct = mp.get("lift_pct")
        except Exception:
            pass

    diagnostics: dict[str, Any] = {
        "abc_melody": abc_health,
        "spectral_bands": {
            "low": round(spec_low, 4),
            "mid": round(spec_mid, 4),
            "high": round(spec_high, 4),
            "status": spectral_band_status,
        },
        "onnx_audit": onnx_audit,
        "modal_fit": {
            "expected_mode": expected_mode,
            "detected_mode": detected_modal_mode,
            "in_scale_pct": modal_in_scale_pct,
            "lift_pct": modal_lift_pct,
            "scale_chroma_energy": modal_sce,
            "status": modal_status,
        },
    }
    if hardware_purity is not None:
        diagnostics["hardware_purity"] = hardware_purity

    result: dict[str, Any] = {
        "id": recipe["id"],
        "category": recipe.get("category", ""),
        "ensemble_id": recipe.get("ensemble_id", ""),
        "name": recipe.get("name", {}),
        "audio_path": str(audio_path),
        "filename": audio_path.name,
        "analyzer_domain": analyzer_domain,
        "purity_profile": purity_profile,
        "total_score": total,
        "grade": grade,
        "passed": passed,
        "breakdown": {
            "plan_adherence": score_plan,
            "audio_fidelity": score_tech,
            "semantic_alignment": score_semantic,
            "acoustic_profile": score_acoustic,
        },
        "requested": {
            "bpm": req_bpm,
            "keyscale": recipe.get("keyscale"),
            "mode_flavor": recipe.get("mode_flavor"),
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
        "scale_chroma_energy": scale_chroma,
        "diagnostics": diagnostics,
        "elapsed_seconds": meta.get("elapsed_seconds"),
        "issues": issues,
        "warnings": warnings,
        "fatal_issues": fatal_issues,
        "remediations": remediations,
    }
    inspection = build_qa_inspection_payload(result, loop_mode=bool(recipe.get("loop_mode", False)))
    result["qa_checks"] = inspection["checks"]
    result["spectral_bars"] = inspection["spectral_bars"]
    return result


def _infer_expected_profile_from_text(
    style_text: str,
    instruments: dict[str, list[str]],
    *,
    instrumental: bool,
) -> dict[str, Any]:
    low = (
        style_text
        + " "
        + " ".join(
            (instruments.get("lead") or [])
            + (instruments.get("rhythm") or [])
            + (instruments.get("texture") or [])
        )
    ).lower()
    is_calm = any(
        tok in low
        for tok in (
            "ambient",
            "meditative",
            "drone",
            "drumless",
            "minimalist",
            "solo piano",
            "felt piano",
            "soundscape",
            "lullaby",
            "space",
        )
    )
    rhythm_list = [str(x).lower() for x in (instruments.get("rhythm") or []) if str(x).strip()]
    is_drumless = any("no drums" in r or "drumless" in r for r in rhythm_list) or any(
        tok in low for tok in ("no drums", "drumless", "without drums", "no percussion")
    )
    active_rhythm = [r for r in rhythm_list if "no drums" not in r and "drumless" not in r]
    low_clean = re.sub(r"\b(?:no\s+drums?|drumless|without\s+drums?|no\s+percussion)\b", "", low)
    has_rhythm = bool(active_rhythm) or any(
        re.search(rf"\b{tok}\b", low_clean)
        for tok in ("drum", "drums", "percussion", "beat", "beats", "kick", "snare", "groove", "funk", "pop", "rock", "8-bit", "chiptune")
    )
    percussive = False if is_drumless else (has_rhythm or not is_calm)
    return {
        "energy": "low" if is_calm else "medium",
        "percussive": percussive,
        "stereo_wide": True,
        "vocal": not instrumental,
    }


def evaluate_track_record_qa(
    track: dict[str, Any],
    recipe_payload: dict[str, Any] | None = None,
    *,
    models_dir: Path | None = None,
) -> dict[str, Any] | None:
    """Fast CPU per-track quantitative QA evaluator returning a compact normalized scorecard.

    Handles both Music and SFX TrackRecords. Never raises on missing/corrupt audio or missing ffmpeg;
    returns ``None`` cleanly if audio cannot be located or decoded.
    """
    try:
        if not isinstance(track, dict):
            return None
        raw_audio = str(track.get("audio_path") or "").strip()
        if not raw_audio:
            return None
        audio_path = Path(raw_audio).expanduser()
        if not audio_path.is_file():
            return None

        creation_mode = str(track.get("creation_mode") or "").strip().lower()
        genre_key = str(track.get("genre_key") or "").strip().lower()
        is_sfx = creation_mode == "sfx" or genre_key.startswith("sfx")
        template_id = str(track.get("template_id") or "").strip()
        plan = track.get("plan") if isinstance(track.get("plan"), dict) else {}

        if is_sfx:
            if template_id and template_id in PRESET_BY_ID:
                sfx_preset = copy.deepcopy(PRESET_BY_ID[template_id])
            else:
                sfx_preset = {
                    "id": str(track.get("id") or "sfx-custom"),
                    "category": "sfx-cinema-film",
                    "ensemble_id": "sfx-foley-rack",
                    "sfx_profile": "impact",
                    "duration": None,
                }
            planned_sfx_dur = (
                track.get("planned_duration")
                or track.get("target_duration")
                or track.get("duration")
                or plan.get("duration")
            )
            if planned_sfx_dur not in (None, ""):
                try:
                    sfx_preset["duration"] = float(planned_sfx_dur)
                except (TypeError, ValueError):
                    pass

            raw_sfx = evaluate_sfx_track(
                sfx_preset,
                audio_path,
                {
                    "plan": plan,
                    "duration_seconds": track.get("duration_seconds"),
                    "elapsed_seconds": track.get("elapsed_seconds"),
                },
            )
            if not isinstance(raw_sfx, dict) or raw_sfx.get("error"):
                return None

            bd = raw_sfx.get("breakdown") or {}
            dur_fit = round(float(bd.get("duration_fit", 0.0)), 1)
            sig_qual = round(float(bd.get("signal_quality", 0.0)), 1)
            spec_fit = round(float(bd.get("spectral_fit", 0.0)), 1)
            env_fit = round(float(bd.get("envelope_fit", 0.0)), 1)
            total = round(min(100.0, float(raw_sfx.get("total_score", dur_fit + sig_qual + spec_fit + env_fit))), 1)
            grade = "S" if total >= 95.0 else ("A" if total >= 90.0 else ("B" if total >= 80.0 else "C"))

            sfx_m = raw_sfx.get("metrics") or {}
            sfx_am = raw_sfx.get("audio_metrics") or {}
            clipped_ratio_val = sfx_m.get("clipped_ratio", sfx_am.get("clipped_ratio"))
            issues: list[str] = []
            if dur_fit < 25.0:
                issues.append(f"SFX duration drift: actual {sfx_m.get('actual_duration')}s vs target {sfx_m.get('target_duration')}s")
            if isinstance(clipped_ratio_val, (int, float)) and float(clipped_ratio_val) > 0.02:
                issues.append(f"SFX audio clipping: clipped_ratio={float(clipped_ratio_val):.4f} (> 0.02)")
            if sig_qual < 25.0:
                issues.append("SFX loudness, peak, or active energy below target")
            if env_fit < 25.0:
                issues.append("SFX transient envelope / crest factor below target")
            if spec_fit < 25.0:
                issues.append("SFX spectral character outside target profile")

            sfx_card: dict[str, Any] = {
                "total_score": total,
                "grade": grade,
                "passed": bool(total >= 90.0),
                "kind": "sfx",
                "analyzer_domain": "film_sfx",
                "purity_profile": "none",
                "breakdown": {
                    "duration_fit": dur_fit,
                    "signal_quality": sig_qual,
                    "spectral_fit": spec_fit,
                    "envelope_fit": env_fit,
                },
                "metrics": {
                    "rms_dbfs": sfx_m.get("rms_db", sfx_am.get("rms_dbfs")),
                    "peak_dbfs": sfx_m.get("peak_db"),
                    "clipped_ratio": clipped_ratio_val,
                    "duration_seconds": sfx_m.get("actual_duration", sfx_am.get("duration_seconds")),
                    "spectral_centroid_hz": sfx_m.get("centroid_hz", sfx_am.get("spectral_centroid_hz")),
                },
                "issues": issues,
                "warnings": [],
                "fatal_issues": [],
                "remediations": [],
            }
            sfx_inspection = build_qa_inspection_payload(sfx_card)
            sfx_card["qa_checks"] = sfx_inspection["checks"]
            sfx_card["spectral_bars"] = sfx_inspection["spectral_bars"]
            return sfx_card

        # Music track: build accurate recipe from preset (including variant/legacy alias) or synthetic composition
        comp_for_variant = (
            recipe_payload.get("composition")
            if isinstance(recipe_payload, dict) and isinstance(recipe_payload.get("composition"), dict)
            else {}
        )
        req_variant_id = str(
            track.get("variant_id") or comp_for_variant.get("baseVariantId") or ""
        ).strip() or None
        resolved_tpl: dict[str, Any] | None = None
        if template_id:
            if req_variant_id and req_variant_id != "default":
                resolved_tpl, _ = get_preset_or_variant(template_id, req_variant_id)
            if resolved_tpl is None:
                resolved_tpl = PRESET_BY_ID.get(template_id)
        if resolved_tpl is not None:
            recipe = copy.deepcopy(resolved_tpl)
            if track.get("bpm") not in (None, ""):
                recipe["bpm"] = track["bpm"]
            if str(track.get("keyscale") or "").strip():
                recipe["keyscale"] = str(track["keyscale"]).strip()
            if track.get("timesignature") not in (None, ""):
                try:
                    recipe["timesignature"] = int(str(track["timesignature"]).split("/")[0])
                except (TypeError, ValueError):
                    pass
            dur_ov = (
                track.get("planned_duration")
                or track.get("target_duration")
                or track.get("duration")
            )
            if dur_ov not in (None, ""):
                try:
                    recipe["duration"] = float(dur_ov)
                except (TypeError, ValueError):
                    pass
            if "instrumental" in track:
                recipe["instrumental"] = bool(track["instrumental"])
            lang_ov = str(track.get("language") or "").strip()
            if lang_ov:
                recipe["language"] = lang_ov
        else:
            comp = (
                recipe_payload.get("composition")
                if isinstance(recipe_payload, dict) and isinstance(recipe_payload.get("composition"), dict)
                else {}
            )
            instruments: dict[str, list[str]] = {
                "lead": [],
                "harmony": [],
                "bass": [],
                "rhythm": [],
                "texture": [],
            }
            mixing_post: list[str] = []
            motifs: list[str] = []
            emotions: list[str] = []
            atmospheres: list[str] = []
            mode_flavor: str | None = None

            def _collect_blocks(blocks: Any) -> None:
                nonlocal mode_flavor
                if not isinstance(blocks, list):
                    return
                for blk in blocks:
                    if not isinstance(blk, dict) or not blk.get("enabled", True):
                        continue
                    kind = str(blk.get("kind") or "").strip().lower()
                    val = str(blk.get("value") or blk.get("labelEn") or "").strip()
                    if not val:
                        continue
                    if kind == "instrument":
                        role = str(blk.get("role") or "lead").strip().lower()
                        if role not in instruments:
                            role = "lead"
                        if val not in instruments[role]:
                            instruments[role].append(val)
                    elif kind == "mixing":
                        if val not in mixing_post:
                            mixing_post.append(val)
                    elif kind == "motif":
                        if val not in motifs:
                            motifs.append(val)
                    elif kind == "emotion":
                        if val not in emotions:
                            emotions.append(val)
                    elif kind == "atmosphere":
                        if val not in atmospheres:
                            atmospheres.append(val)
                    elif kind == "mode" and not mode_flavor:
                        mode_flavor = val.lower()

            _collect_blocks(comp.get("globalBlocks"))
            for stg in comp.get("stages") or []:
                if isinstance(stg, dict) and stg.get("enabled", True):
                    _collect_blocks(stg.get("blocks"))

            style_parts = [
                str(comp.get("styleEn") or "").strip(),
                str(comp.get("freePrompt") or "").strip(),
            ]
            style_en = " ".join(p for p in style_parts if p).strip() or str(track.get("prompt") or "").strip()
            instrumental = bool(track.get("instrumental", comp.get("instrumental", True)))
            req_lang = str(track.get("language") or comp.get("language") or "").strip()
            req_bpm = track.get("bpm") if track.get("bpm") not in (None, "") else comp.get("bpm")
            req_key = str(track.get("keyscale") or comp.get("keyscale") or "").strip()
            raw_meter = track.get("timesignature") or comp.get("timesignature") or 4
            try:
                req_meter = int(str(raw_meter).split("/")[0])
            except (TypeError, ValueError):
                req_meter = 4
            planned_dur = (
                track.get("planned_duration")
                or track.get("target_duration")
                or track.get("duration")
                or comp.get("duration")
                or plan.get("duration")
            )
            req_dur: float | None = None
            if planned_dur not in (None, ""):
                try:
                    req_dur = float(planned_dur)
                except (TypeError, ValueError):
                    req_dur = None

            recipe = {
                "id": str(track.get("id") or "custom"),
                "category": genre_key or "custom",
                "ensemble_id": "",
                "name": {"en": str(track.get("title") or "Custom Track"), "zh-CN": str(track.get("title") or "Custom Track")},
                "style": {"en": style_en, "zh-CN": style_en},
                "instruments": instruments,
                "mixing_post": mixing_post,
                "motif": {"en": ", ".join(motifs), "zh-CN": ", ".join(motifs)} if motifs else {},
                "emotion": {"en": ", ".join(emotions), "zh-CN": ", ".join(emotions)} if emotions else {},
                "atmosphere": {"en": ", ".join(atmospheres), "zh-CN": ", ".join(atmospheres)} if atmospheres else {},
                "mode_flavor": mode_flavor,
                "bpm": req_bpm,
                "keyscale": req_key,
                "timesignature": req_meter,
                "duration": req_dur,
                "instrumental": instrumental,
                "language": req_lang,
                "expected_profile": _infer_expected_profile_from_text(
                    style_en, instruments, instrumental=instrumental
                ),
            }

        # Forward V8.6 purity_profile / render_engine / nes_drum_mode / loop_mode so hardware renders evaluate cleanly
        render_engine = str(track.get("render_engine") or "").strip().lower()
        track_purity = str(
            track.get("purity_profile")
            or comp_for_variant.get("purity_profile")
            or comp_for_variant.get("purityProfile")
            or ""
        ).strip()
        if track_purity:
            recipe["purity_profile"] = track_purity
        elif render_engine == "nes-2a03-hardware":
            recipe["purity_profile"] = "nes-2a03-pure"
            if not recipe.get("ensemble_id"):
                recipe["ensemble_id"] = "nes-2a03-chip"
            if not recipe.get("category") or recipe.get("category") == "custom":
                recipe["category"] = "game-retro"
        drum_mode_val = str(track.get("nes_drum_mode") or track.get("drum_mode") or "").strip().lower()
        if drum_mode_val:
            recipe["nes_drum_mode"] = drum_mode_val
            if drum_mode_val == "none":
                recipe.setdefault("expected_profile", {})["percussive"] = False
        if "loop_mode" in track:
            recipe["loop_mode"] = bool(track["loop_mode"])
        elif "loopMode" in comp_for_variant:
            recipe["loop_mode"] = bool(comp_for_variant["loopMode"])

        raw_music = evaluate_track(
            recipe,
            audio_path,
            {
                "plan": plan,
                "prompt": track.get("prompt"),
                "duration_seconds": track.get("duration_seconds") or track.get("duration"),
                "elapsed_seconds": track.get("elapsed_seconds"),
                "score_abc": track.get("score_abc"),
                "score_path": track.get("score_path"),
                "render_engine": track.get("render_engine"),
                "nes_drum_mode": drum_mode_val or None,
            },
            models_dir=models_dir,
        )
        am = raw_music.get("audio_metrics") or {}
        if not am.get("valid"):
            return None

        bd = raw_music.get("breakdown") or {}
        total = round(float(raw_music.get("total_score", 0.0)), 1)
        grade = str(
            raw_music.get("grade")
            or ("S" if total >= 95.0 else ("A" if total >= 90.0 else ("B" if total >= 80.0 else "C")))
        )
        diagnostics_out = copy.deepcopy(raw_music.get("diagnostics"))
        # Never leak private on-demand recipe_payload strings (e.g. freestyle mode block) into tracks_index.json
        if (
            isinstance(diagnostics_out, dict)
            and isinstance(diagnostics_out.get("modal_fit"), dict)
            and not (template_id and template_id in PRESET_BY_ID)
            and not str(track.get("mode_flavor") or "").strip()
        ):
            diagnostics_out["modal_fit"]["expected_mode"] = None

        music_card: dict[str, Any] = {
            "total_score": total,
            "grade": grade,
            "passed": bool(raw_music.get("passed", total >= 90.0)),
            "kind": "music",
            "analyzer_domain": raw_music.get("analyzer_domain", "standard_music"),
            "purity_profile": raw_music.get("purity_profile", "none"),
            "breakdown": {
                "plan_adherence": round(float(bd.get("plan_adherence", 0.0)), 1),
                "audio_fidelity": round(float(bd.get("audio_fidelity", 0.0)), 1),
                "semantic_alignment": round(float(bd.get("semantic_alignment", 0.0)), 1),
                "acoustic_profile": round(float(bd.get("acoustic_profile", 0.0)), 1),
            },
            "metrics": {
                "rms_dbfs": am.get("rms_dbfs"),
                "crest_db": am.get("crest_db"),
                "clipped_ratio": am.get("clipped_ratio"),
                "stereo_width": am.get("stereo_width"),
                "onset_density_hz": am.get("onset_density_hz"),
                "spectral_centroid_hz": am.get("spectral_centroid_hz"),
                "scale_chroma_energy": raw_music.get("scale_chroma_energy"),
            },
            "diagnostics": diagnostics_out,
            "issues": list(raw_music.get("issues") or []),
            "warnings": list(raw_music.get("warnings") or []),
            "fatal_issues": list(raw_music.get("fatal_issues") or []),
            "remediations": list(raw_music.get("remediations") or []),
        }
        music_inspection = build_qa_inspection_payload(
            music_card,
            loop_mode=bool(recipe.get("loop_mode", False)),
        )
        music_card["qa_checks"] = music_inspection["checks"]
        music_card["spectral_bars"] = music_inspection["spectral_bars"]
        return music_card
    except Exception:
        return None


@contextlib.contextmanager
def _making_room(audio_path: Path) -> Iterator[None]:
    """The sample that is there and its details stay under another name; they may be the user's. They get their names back
    when no new one is made, but not beside a new one that is half done: that would pass for a finished sample."""
    kept: list[tuple[Path, Path]] = []
    try:
        for path in (audio_path, audio_path.with_suffix(".abc"), audio_path.with_suffix(".meta.json")):
            if path.exists():
                kept.append((set_aside(path), path))
        yield
    except BaseException:
        if not os.path.lexists(audio_path):
            for aside, path in kept:
                with contextlib.suppress(OSError):  # What stopped the work is the news.
                    if not os.path.lexists(path):
                        os.rename(aside, path)
        raise


def run_control_ablations(
    mgr: AceMusicManager,
    out_dir: Path,
    *,
    skip_existing: bool = True,
    progress_cb: Any = None,
) -> list[dict[str, Any]]:
    """Run the 6-Axis Musical Prompt Control Effectiveness Benchmark on local GPU."""
    ablation_dir = out_dir / "ablations"
    ablation_dir.mkdir(parents=True, exist_ok=True)

    def _run_one(case_id: str, recipe: dict[str, Any], prompt_lang: str = "en") -> dict[str, Any]:
        compiled = compile_musician_recipe(recipe, prompt_lang=prompt_lang)
        opts = compiled["engine_options"]
        out_path = ablation_dir / f"{case_id}.mp3"
        meta_path = out_path.with_suffix(".meta.json")
        if skip_existing and out_path.is_file() and out_path.stat().st_size > 1024 and meta_path.is_file():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        else:
            if progress_cb:
                progress_cb(f"[control-axis] Generating {case_id} ({prompt_lang}) ...")
            with _making_room(out_path):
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
                    sampler=opts.get("sampler"),
                    steps=opts.get("steps"),
                    sampling=opts.get("sampling"),
                    cfg_scale=opts.get("cfg_scale"),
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

    # ==================== AXIS 1: Instrument Control (乐器控制力) ====================
    # Same tempo (108 BPM), same key (D major), same 4/4 meter — isolate 3 completely different instrument ensembles
    inst_piano = _run_one(
        "axis1-inst-felt-piano",
        apply_recipe_overrides(
            PRESET_BY_ID["30-minimalist-felt-piano"],
            {"bpm": 108, "keyscale": "D major", "timesignature": 4, "duration": 25, "seed": 9101, "lock_plan_caption": True},
        ),
    )
    inst_8bit = _run_one(
        "axis1-inst-8bit-chip",
        apply_recipe_overrides(
            PRESET_BY_ID["01-8bit-virtuoso"],
            {"bpm": 108, "keyscale": "D major", "timesignature": 4, "duration": 25, "seed": 9101, "lock_plan_caption": True},
        ),
    )
    inst_guzheng = _run_one(
        "axis1-inst-guzheng",
        apply_recipe_overrides(
            PRESET_BY_ID["31-guofeng-classic-ensemble"],
            {"bpm": 108, "keyscale": "D major", "timesignature": 4, "duration": 25, "seed": 9101, "lock_plan_caption": True},
        ),
    )
    c_piano = inst_piano["audio_metrics"].get("spectral_centroid_hz", 0)
    c_8bit = inst_8bit["audio_metrics"].get("spectral_centroid_hz", 0)
    c_guzheng = inst_guzheng["audio_metrics"].get("spectral_centroid_hz", 0)
    inst_caps_ok = (
        "piano" in str(inst_piano["planned"]["caption"]).lower()
        and ("8-bit" in str(inst_8bit["planned"]["caption"]).lower() or "square" in str(inst_8bit["planned"]["caption"]).lower())
        and ("guzheng" in str(inst_guzheng["planned"]["caption"]).lower() or "flute" in str(inst_guzheng["planned"]["caption"]).lower())
    )
    timbre_spread = max(c_piano, c_8bit, c_guzheng) - min(c_piano, c_8bit, c_guzheng)
    axis1_pass = inst_caps_ok and timbre_spread >= 150.0 and min(inst_piano["total_score"], inst_8bit["total_score"], inst_guzheng["total_score"]) >= 90.0
    axis1_score = round(min(100.0, (inst_piano["total_score"] + inst_8bit["total_score"] + inst_guzheng["total_score"]) / 3.0 + (2.0 if timbre_spread >= 250 else 0.0)), 1)

    # ==================== AXIS 2: Melody & Motif Control (旋律与动机控制力) ====================
    # Same instrument (Solo Piano), same BPM (112), same key (C major) — contrast rapid 16th staccato arpeggio motif vs sparse slow breathing motif
    base_motif = PRESET_BY_ID["30-minimalist-felt-piano"]
    motif_arp = _run_one(
        "axis2-motif-baroque-arp",
        apply_recipe_overrides(
            base_motif,
            {
                "bpm": 112,
                "keyscale": "C major",
                "timesignature": 4,
                "duration": 25,
                "seed": 9201,
                "lock_plan_caption": True,
                "motif": {"en": "rapid staccato 16th-note baroque arpeggio motif", "zh-CN": "高速十六分音符巴洛克跳音琶音动机"},
                "dynamic_arc": {"en": "continuous brisk articulated arpeggiated piano runs throughout", "zh-CN": "全程颗粒感清晰的快速琶音流动"},
                "expected_profile": {"energy": "medium", "percussive": True, "stereo_wide": True, "vocal": False},
            },
        ),
    )
    motif_sparse = _run_one(
        "axis2-motif-sparse-breath",
        apply_recipe_overrides(
            base_motif,
            {
                "bpm": 112,
                "keyscale": "C major",
                "timesignature": 4,
                "duration": 25,
                "seed": 9202,
                "lock_plan_caption": True,
                "motif": {"en": "sparse intimate 3-note breathing motif with long sustained pauses", "zh-CN": "稀疏留白三音呼吸动机与绵长停顿"},
                "dynamic_arc": {"en": "unhurried sparse sustained chords with wide silence between notes", "zh-CN": "从容稀疏的长音与大量留白"},
                "expected_profile": {"energy": "low", "percussive": False, "stereo_wide": True, "vocal": False},
            },
        ),
    )
    od_arp = motif_arp["audio_metrics"].get("onset_density_hz", 0)
    od_sparse = motif_sparse["audio_metrics"].get("onset_density_hz", 0)
    motif_caps_ok = (
        "arpeggio" in str(motif_arp["planned"]["caption"]).lower()
        and ("sparse" in str(motif_sparse["planned"]["caption"]).lower() or "breathing" in str(motif_sparse["planned"]["caption"]).lower())
    )
    motif_delta_ok = od_arp >= od_sparse
    axis2_pass = motif_caps_ok and motif_delta_ok and min(motif_arp["total_score"], motif_sparse["total_score"]) >= 90.0
    axis2_score = round(min(100.0, (motif_arp["total_score"] + motif_sparse["total_score"]) / 2.0 + (2.0 if od_arp > od_sparse + 0.3 else 0.0)), 1)

    # ==================== AXIS 3: Mode & Key Control (调式与调性控制力) ====================
    key_maj = _run_one(
        "ablation-key-cmaj",
        apply_recipe_overrides(
            PRESET_BY_ID["30-minimalist-felt-piano"],
            {
                "keyscale": "C major",
                "mode_flavor": "ionian",
                "emotion": {"en": "bright, warm, hopeful, and uplifting", "zh-CN": "明亮、温暖、充满希望"},
                "seed": 8201,
                "duration": 25,
            },
        ),
    )
    key_min = _run_one(
        "ablation-key-dmin",
        apply_recipe_overrides(
            PRESET_BY_ID["30-minimalist-felt-piano"],
            {
                "keyscale": "D minor",
                "mode_flavor": "aeolian",
                "emotion": {"en": "melancholic, wistful, somber, and introspective", "zh-CN": "忧郁、惆怅、深沉内省"},
                "seed": 8201,
                "duration": 25,
            },
        ),
    )
    key_phryg = _run_one(
        "axis3-mode-phrygian-boss",
        apply_recipe_overrides(
            PRESET_BY_ID["03-8bit-boss-battle"],
            {"keyscale": "E minor", "mode_flavor": "phrygian", "duration": 25, "seed": 9301, "lock_plan_caption": True},
        ),
    )
    axis3_pass = (
        _norm_key(key_maj["planned"]["keyscale"]) == "c major"
        and _norm_key(key_min["planned"]["keyscale"]) == "d minor"
        and _norm_key(key_phryg["planned"]["keyscale"]) == "e minor"
        and "phrygian" in str(key_phryg["planned"]["caption"]).lower()
    )
    avg_chroma = round((key_maj["scale_chroma_energy"] + key_min["scale_chroma_energy"] + key_phryg["scale_chroma_energy"]) / 3.0, 3)
    axis3_score = round(min(100.0, (key_maj["total_score"] + key_min["total_score"] + key_phryg["total_score"]) / 3.0 + (2.5 if axis3_pass else 0.0)), 1)

    # ==================== AXIS 4: Emotion & Dynamic Arc Control (情感与动态控制力) ====================
    emo_calm = _run_one(
        "axis4-emo-meditative-calm",
        apply_recipe_overrides(
            PRESET_BY_ID["14-orchestra-nordic-mist"],
            {
                "bpm": 64,
                "duration": 25,
                "seed": 9401,
                "lock_plan_caption": True,
                "emotion": {"en": "deeply calm, hushed, meditative, and peaceful stillness", "zh-CN": "极度沉静、冥想、轻声安宁"},
                "dynamic_arc": {"en": "steady whisper-soft sustained orchestral veil without percussion", "zh-CN": "平稳耳语般轻柔无打击乐长音"},
            },
        ),
    )
    emo_epic = _run_one(
        "axis4-emo-heroic-climax",
        apply_recipe_overrides(
            PRESET_BY_ID["13-orchestra-epic-symphony"],
            {
                "bpm": 96,
                "duration": 25,
                "seed": 9402,
                "lock_plan_caption": True,
                "emotion": {"en": "urgent, triumphant, explosive heroic glory", "zh-CN": "高燃、凯旋、宏大爆发英雄荣耀"},
                "dynamic_arc": {"en": "starts sparse and quiet, swells powerfully to a massive brass and timpani climax", "zh-CN": "从稀疏轻起逐步爆发至宏大铜管定音鼓高潮"},
            },
        ),
    )
    emo_contrast = (
        emo_epic["audio_metrics"].get("rms_dbfs", -30) > emo_calm["audio_metrics"].get("rms_dbfs", -30)
        or emo_epic["audio_metrics"].get("onset_density_hz", 0) > emo_calm["audio_metrics"].get("onset_density_hz", 0)
    )
    axis4_pass = emo_contrast and min(emo_calm["total_score"], emo_epic["total_score"]) >= 90.0
    axis4_score = round(min(100.0, (emo_calm["total_score"] + emo_epic["total_score"]) / 2.0 + (2.0 if emo_contrast else 0.0)), 1)

    # ==================== AXIS 5: Tempo & Meter Control (速度与拍号控制力) ====================
    base_pop = PRESET_BY_ID["19-modern-pop-groove"]
    bpm_slow = _run_one("ablation-bpm-72", apply_recipe_overrides(base_pop, {"bpm": 72, "seed": 8101, "duration": 25}))
    bpm_fast = _run_one("ablation-bpm-140", apply_recipe_overrides(base_pop, {"bpm": 140, "seed": 8101, "duration": 25}))
    meter_waltz = _run_one("axis5-meter-3-4-waltz", apply_recipe_overrides(PRESET_BY_ID["17-chamber-string-quartet"], {"bpm": 92, "timesignature": 3, "seed": 9501, "duration": 25}))
    axis5_pass = (
        abs(float(bpm_slow["planned"]["bpm"] or 0) - 72) <= 1
        and abs(float(bpm_fast["planned"]["bpm"] or 0) - 140) <= 1
        and str(meter_waltz["planned"]["timesignature"]).startswith("3")
        and bpm_fast["audio_metrics"].get("onset_density_hz", 0) >= bpm_slow["audio_metrics"].get("onset_density_hz", 0)
    )
    axis5_score = round(min(100.0, (bpm_slow["total_score"] + bpm_fast["total_score"] + meter_waltz["total_score"]) / 3.0 + (2.5 if axis5_pass else 0.0)), 1)

    # ==================== AXIS 6: Atmosphere, Mixing, Bilingual & Vocal Control (氛围混音与双语人声) ====================
    mix_dry = _run_one("ablation-mix-dry-8bit", apply_recipe_overrides(PRESET_BY_ID["01-8bit-virtuoso"], {"seed": 8301, "duration": 25, "lock_plan_caption": True}))
    mix_wet = _run_one("ablation-mix-wet-space", apply_recipe_overrides(PRESET_BY_ID["36-space-ambient-drift"], {"seed": 8302, "duration": 25, "lock_plan_caption": True}))
    zh_8bit = _run_one("ablation-lang-zh-8bit", apply_recipe_overrides(PRESET_BY_ID["01-8bit-virtuoso"], {"seed": 8401, "duration": 25}), prompt_lang="zh-CN")
    en_8bit = _run_one("ablation-lang-en-8bit", apply_recipe_overrides(PRESET_BY_ID["01-8bit-virtuoso"], {"seed": 8401, "duration": 25}), prompt_lang="en")
    voc_en = _run_one("ablation-vocal-en", apply_recipe_overrides(PRESET_BY_ID["20-synthpop-vocal-en"], {"seed": 8502, "duration": 35}))
    voc_zh = _run_one("ablation-vocal-zh", apply_recipe_overrides(PRESET_BY_ID["21-guofeng-vocal-zh"], {"seed": 8503, "duration": 35}), prompt_lang="zh-CN")
    axis6_pass = (
        mix_dry["audio_metrics"].get("onset_density_hz", 0) > mix_wet["audio_metrics"].get("onset_density_hz", 0)
        and mix_wet["audio_metrics"].get("stereo_width", 0) > mix_dry["audio_metrics"].get("stereo_width", 0)
        and min(zh_8bit["total_score"], en_8bit["total_score"], voc_en["total_score"], voc_zh["total_score"]) >= 90.0
        and str(voc_en["planned"]["language"] or "").lower().startswith("en")
        and str(voc_zh["planned"]["language"] or "").lower().startswith("zh")
    )
    axis6_score = round(
        (mix_dry["total_score"] + mix_wet["total_score"] + zh_8bit["total_score"] + en_8bit["total_score"] + voc_en["total_score"] + voc_zh["total_score"]) / 6.0,
        1,
    )

    return [
        {
            "id": "axis1-instrument-control",
            "axis": "Instrument Control",
            "title": {"zh-CN": "轴 1 · 乐器控制力 (钢琴 vs 8-bit 芯片 vs 古筝竹笛)", "en": "Axis 1 · Instrument Control (Piano vs 8-bit vs Guzheng)"},
            "passed": axis1_pass,
            "score": axis1_score,
            "summary": (
                f"Same 108 BPM / D major; spectral centroids: Piano={c_piano} Hz, 8-bit={c_8bit} Hz, Guzheng={c_guzheng} Hz "
                f"(spread {round(timbre_spread, 1)} Hz); Plan instrument lock={'PASS' if inst_caps_ok else 'FAIL'}"
            ),
            "cases": [inst_piano, inst_8bit, inst_guzheng],
        },
        {
            "id": "axis2-melody-motif-control",
            "axis": "Melody & Motif Control",
            "title": {"zh-CN": "轴 2 · 旋律与动机控制力 (16 分跳音琶音 vs 稀疏三音留白)", "en": "Axis 2 · Melody & Motif Control (Staccato Arpeggio vs Sparse Breath)"},
            "passed": axis2_pass,
            "score": axis2_score,
            "summary": (
                f"Same Solo Piano 112 BPM / C major; onset density: Staccato Arpeggio={od_arp} Hz vs Sparse Breathing={od_sparse} Hz; "
                f"Plan motif lock={'PASS' if motif_caps_ok else 'FAIL'}"
            ),
            "cases": [motif_arp, motif_sparse],
        },
        {
            "id": "axis3-mode-key-control",
            "axis": "Mode & Key Control",
            "title": {"zh-CN": "轴 3 · 调式与调性控制力 (C 大调 / D 小调 / E 弗里吉亚)", "en": "Axis 3 · Mode & Key Control (C Maj Ionian / D Min Aeolian / E Phrygian)"},
            "passed": axis3_pass,
            "score": axis3_score,
            "summary": (
                f"Plan keyscale locked '{key_maj['planned']['keyscale']}' / '{key_min['planned']['keyscale']}' / '{key_phryg['planned']['keyscale']}'; "
                f"in-scale chromagram energy avg={avg_chroma:.3f}"
            ),
            "cases": [key_maj, key_min, key_phryg],
        },
        {
            "id": "axis4-emotion-dynamics-control",
            "axis": "Emotion & Dynamics Control",
            "title": {"zh-CN": "轴 4 · 情感与动态弧线控制力 (静谧冥想 vs 史诗爆发)", "en": "Axis 4 · Emotion & Dynamic Arc Control (Meditative Calm vs Heroic Climax)"},
            "passed": axis4_pass,
            "score": axis4_score,
            "summary": (
                f"Calm RMS={emo_calm['audio_metrics']['rms_dbfs']} dBFS / onset={emo_calm['audio_metrics']['onset_density_hz']} Hz "
                f"vs Epic RMS={emo_epic['audio_metrics']['rms_dbfs']} dBFS / onset={emo_epic['audio_metrics']['onset_density_hz']} Hz "
                f"(swell={emo_epic['audio_metrics']['dynamic_swell_db']:+.1f} dB)"
            ),
            "cases": [emo_calm, emo_epic],
        },
        {
            "id": "axis5-tempo-meter-control",
            "axis": "Tempo & Meter Control",
            "title": {"zh-CN": "轴 5 · 速度与拍号控制力 (72 vs 140 BPM & 3/4 华尔兹)", "en": "Axis 5 · Tempo & Meter Control (72 vs 140 BPM & 3/4 Waltz)"},
            "passed": axis5_pass,
            "score": axis5_score,
            "summary": (
                f"Plan BPM locked {bpm_slow['planned']['bpm']} vs {bpm_fast['planned']['bpm']} "
                f"(onset {bpm_slow['audio_metrics']['onset_density_hz']} vs {bpm_fast['audio_metrics']['onset_density_hz']} Hz); "
                f"Waltz meter locked {meter_waltz['planned']['timesignature']}/4"
            ),
            "cases": [bpm_slow, bpm_fast, meter_waltz],
        },
        {
            "id": "axis6-mix-bilingual-vocal",
            "axis": "Atmosphere, Mixing & Bilingual Control",
            "title": {"zh-CN": "轴 6 · 氛围混音、双语提示词与中英人声分离", "en": "Axis 6 · Mixing Space, Bilingual Prompts & Vocal Separation"},
            "passed": axis6_pass,
            "score": axis6_score,
            "summary": (
                f"Dry 8-bit W={mix_dry['audio_metrics']['stereo_width']} vs Space W={mix_wet['audio_metrics']['stereo_width']}; "
                f"Bilingual 8-bit zh={zh_8bit['total_score']}/en={en_8bit['total_score']}; "
                f"Vocals EN={voc_en['planned']['language']}/ZH={voc_zh['planned']['language']}"
            ),
            "cases": [mix_dry, mix_wet, zh_8bit, en_8bit, voc_en, voc_zh],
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
    """Run full 3-tier Musician QA: static option audit + 36 real presets + 6-axis control ablations."""
    out_dir = out_dir.expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    mgr.ensure_ready(auto_start=True)

    catalog_audit = audit_music_options_catalog()
    if progress_cb:
        progress_cb(
            f"[tier1-static] Catalog & Option Integrity: {catalog_audit['score']}/100 "
            f"({'PASS' if catalog_audit['passed'] else 'FAIL'}) — "
            f"{catalog_audit['instrument_option_count']} instruments, {catalog_audit['ensemble_count']} ensembles, "
            f"{catalog_audit['motif_count']} motifs, {catalog_audit['mode_count']} modes, {catalog_audit['mixing_count']} FX"
        )

    targets = [PRESET_BY_ID[pid] for pid in preset_ids] if preset_ids else list(MUSICIAN_PRESETS)
    results_file = out_dir / "qa_results.json"
    preset_results: list[dict[str, Any]] = []

    for idx, preset in enumerate(targets, start=1):
        pid = preset["id"]
        is_sfx = preset.get("creation_mode") == "sfx"
        prompt_lang = "zh-CN" if preset.get("language") == "zh" else "en"
        compiled = compile_musician_recipe(preset, prompt_lang=prompt_lang)
        opts = compiled["engine_options"]
        audio_ext = "wav" if is_sfx else "mp3"
        audio_path = out_dir / f"{pid}.{audio_ext}"
        meta_path = audio_path.with_suffix(".meta.json")

        can_reuse = False
        meta: dict[str, Any] = {}
        if skip_existing and audio_path.is_file() and audio_path.stat().st_size > 1024 and meta_path.is_file():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                target_dur = float(opts.get("duration") or preset.get("duration") or 30.0)
                existing_dur = float(
                    meta.get("duration_seconds")
                    or (meta.get("plan") or {}).get("duration")
                    or 0.0
                )
                dur_tol = max(2.5, target_dur * 0.55) if is_sfx else max(8.0, target_dur * 0.20)
                if existing_dur > 0 and abs(existing_dur - target_dur) <= dur_tol:
                    can_reuse = True
                elif progress_cb:
                    progress_cb(
                        f"[{idx}/{len(targets)}] STALE {audio_path.name} "
                        f"(existing {existing_dur:.1f}s vs target {target_dur}s) — regenerating..."
                    )
            except Exception:
                can_reuse = False

        if can_reuse:
            if progress_cb:
                progress_cb(f"[{idx}/{len(targets)}] RE-EVAL existing {audio_path.name}")
        else:
            if progress_cb:
                progress_cb(f"[{idx}/{len(targets)}] Generating {pid} ({preset.get('bpm')} BPM, {preset.get('keyscale')}, {preset['duration']}s) ...")
            with _making_room(audio_path):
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
                    sampler=opts.get("sampler"),
                    steps=opts.get("steps"),
                    sampling=opts.get("sampling"),
                    cfg_scale=opts.get("cfg_scale"),
                    audio_format=audio_ext,
                    auto_start=True,
                    save_metadata=True,
                )
            if is_sfx:
                process_sfx_audio(res.output_path, trim_silence=True, fade_edges=True, normalize=True)
            meta = res.to_dict()

        ev = evaluate_sfx_track(preset, audio_path, meta) if is_sfx else evaluate_track(preset, audio_path, meta)
        ev["prompt_en"] = compiled["prompt_en"]
        ev["prompt_zh"] = compiled["prompt_zh"]
        ev["compiled_lyrics"] = compiled["compiled_lyrics"]
        preset_results.append(ev)

        _write_qa_json(results_file, catalog_audit, preset_results, [])

    ablations: list[dict[str, Any]] = []
    if include_ablations:
        ablations = run_control_ablations(mgr, out_dir, skip_existing=skip_existing, progress_cb=progress_cb)

    summary = _write_qa_json(results_file, catalog_audit, preset_results, ablations)
    if report_path:
        write_qa_markdown_report(summary, report_path)
    if html_path:
        build_musician_qa_html(summary, html_path, mgr.paths.root)
    return summary


def _earlier_results(results_file: Path) -> dict[str, dict[str, dict[str, Any]]]:
    """Presets and ablations that the file lists, by id. A file that is not as it was written is renamed, not replaced."""
    found: dict[str, dict[str, dict[str, Any]]] = {"presets": {}, "ablations": {}}
    try:
        stored = json.loads(results_file.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return found
    except ValueError:
        stored = None
    sound = isinstance(stored, dict)
    for kind, score in (("presets", "total_score"), ("ablations", "score")):
        rows = stored.get(kind, []) if isinstance(stored, dict) else []
        for row in rows if isinstance(rows, list) else [None]:
            if isinstance(row, dict) and isinstance(row.get("id"), str) and isinstance(row.get(score), (int, float)):
                found[kind][row["id"]] = row
            else:
                sound = False
    if not sound:
        set_aside(results_file)
    return found


def _write_qa_json(
    results_file: Path,
    catalog_audit: dict[str, Any],
    preset_results: list[dict[str, Any]],
    ablations: list[dict[str, Any]],
) -> dict[str, Any]:
    """The file keeps what this run did not score. What is returned, for the report and the gate, is this run alone."""
    earlier = _earlier_results(results_file)
    everything = [list({**earlier[kind], **{row["id"]: row for row in rows}}.values()) for kind, rows in (("presets", preset_results), ("ablations", ablations))]
    _write_json_atomic(results_file, _qa_summary(catalog_audit, *everything))
    return _qa_summary(catalog_audit, preset_results, ablations)


def _qa_summary(
    catalog_audit: dict[str, Any],
    preset_results: list[dict[str, Any]],
    ablations: list[dict[str, Any]],
) -> dict[str, Any]:
    avg_preset = round(sum(r["total_score"] for r in preset_results) / max(1, len(preset_results)), 2)
    min_preset = round(min((r["total_score"] for r in preset_results), default=0.0), 2)
    pass_count = sum(1 for r in preset_results if r.get("passed"))
    ablation_avg = round(sum(a["score"] for a in ablations) / max(1, len(ablations)), 2) if ablations else None
    ablation_pass = sum(1 for a in ablations if a.get("passed"))
    ctrl_score = ablation_avg if ablation_avg is not None else avg_preset
    overall = round(0.15 * catalog_audit["score"] + 0.50 * avg_preset + 0.35 * ctrl_score, 2)

    return {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "model": "ACE-Music/ACE-Music-V1-Flash",
        "catalog_audit": catalog_audit,
        "preset_count": len(preset_results),
        "preset_pass_count": pass_count,
        "preset_avg_score": avg_preset,
        "preset_min_score": min_preset,
        "ablation_count": len(ablations),
        "ablation_pass_count": ablation_pass,
        "ablation_avg_score": ablation_avg,
        "overall_score": overall,
        "passed_90_gate": (
            catalog_audit["passed"]
            and overall >= 90.0
            and pass_count == len(preset_results)
            and (not ablations or ablation_pass == len(ablations))
        ),
        "presets": preset_results,
        "ablations": ablations,
    }


def write_qa_markdown_report(summary: dict[str, Any], dest: Path) -> None:
    """Write comprehensive bilingual-friendly Markdown QA report with Static Audit + 6-Axis Control + 36 Presets."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    ca = summary.get("catalog_audit") or {}
    lines: list[str] = [
        "# Tape Deck — 全项目质检与 6 维控制力实测验收报告 (QA Report)",
        "",
        f"- **评测模型**：`{summary['model']}`（本地 RTX 4070 SUPER GPU 实测）",
        f"- **验收方法规范**：详见 [`docs/QA_METHODOLOGY.md`](QA_METHODOLOGY.md)",
        f"- **生成时间**：`{summary['generated_at']}`",
        f"- **项目综合验收得分**：**{summary['overall_score']} / 100**（门槛 ≥ 90 分：**{'通过 PASS' if summary['passed_90_gate'] else '需优化 FAIL'}**）",
        f"- **Tier 1 · 乐器/乐团/选项库静态质检**：**{ca.get('score', 100)} / 100**（{ca.get('instrument_option_count', 82)} 乐器与音效积木 · {ca.get('ensemble_count', 9)} 乐团机架 · {ca.get('blueprint_count', 8)} 曲式蓝图 · {ca.get('family_count', 7)} 音色家族 · {ca.get('mixing_count', 22)} 混音工艺 · 0 冲突）",
        f"- **Tier 2 · 6 维提示词控制力专项打分**：**{summary.get('ablation_avg_score', '-')} / 100**（通过率 **{summary.get('ablation_pass_count', 0)}/{summary.get('ablation_count', 0)}**）",
        f"- **Tier 3 · {summary['preset_count']} 预设实测音频均分（36 音乐 + 6 影视 SFX）**：**{summary['preset_avg_score']} / 100**（最低分 {summary['preset_min_score']}，通过率 **{summary['preset_pass_count']}/{summary['preset_count']}**）",
        "",
        "## 一、Tier 1：乐器、乐团关联与音乐选项静态质检",
        "",
        "| 检查项 | 结果 |",
        "| --- | --- |",
    ]
    for chk in ca.get("checks", []):
        lines.append(f"| {chk['name']} | **{'PASS' if chk['passed'] else 'FAIL'}** |")

    if summary.get("ablations"):
        lines += [
            "",
            "## 二、Tier 2：提示词 6 维控制力与有效性打分矩阵",
            "",
            "| 控制维度 | 结果 | 得分 | 实测声学与 Plan 证据 |",
            "| --- | --- | ---: | --- |",
        ]
        for ab in summary["ablations"]:
            status = "PASS" if ab["passed"] else "FAIL"
            lines.append(f"| {ab['title']['zh-CN']} | **{status}** | **{ab['score']}** | {ab['summary']} |")

    lines += [
        "",
        f"## 三、Tier 3：{summary['preset_count']} 种预设实测质检明细（36 音乐 + 6 影视 SFX）",
        "",
        "| # | Preset ID | 名称 | 乐团编制 | BPM / 调式 | 时长 | 总分 | 等级 | 乐理/时长 | 工程/声能 | 语义/频谱 | 声学/包络 | 实测特征 (RMS / 质心 / 宽场 / Onset) |",
        "| --- | --- | --- | --- | --- | --- | ---: | --- | ---: | ---: | ---: | ---: | --- |",
    ]

    for idx, r in enumerate(summary["presets"], start=1):
        b = r["breakdown"]
        am = r.get("audio_metrics") or {}
        raw_name = r.get("name")
        name_zh = raw_name.get("zh-CN", r["id"]) if isinstance(raw_name, dict) else str(raw_name or r["id"])
        req = r.get("requested") or {}
        metric_str = (
            f"{am.get('rms_dbfs')} dBFS / {am.get('spectral_centroid_hz')} Hz / W={am.get('stereo_width')} / {am.get('onset_density_hz')} Hz"
            if am.get("valid")
            else "invalid"
        )
        lines.append(
            f"| {idx:02d} | `{r['id']}` | {name_zh} | `{r.get('ensemble_id', '-')}` | {req.get('bpm') or 'SFX'} / {req.get('keyscale') or '-'} | "
            f"{am.get('duration_seconds', '-')}s | **{r['total_score']}** | {r['grade']} | "
            f"{b['plan_adherence']} | {b['audio_fidelity']} | {b['semantic_alignment']} | {b['acoustic_profile']} | {metric_str} |"
        )

    lines += [
        "",
        "## 四、双语试听与回归命令",
        "",
        "- 交互式试听页：`review/musician_qa.html`（`http://127.0.0.1:8788/review/musician_qa.html`）",
        "- 一键复现全套 3 层质检：`./tape-deck musician qa --skip-existing`",
        "",
    ]
    dest.write_text("\n".join(lines), encoding="utf-8")


def build_musician_qa_html(summary: dict[str, Any], dest_html: Path, project_root: Path) -> Path:
    """Build interactive HTML page to audition all 36 Musician Mode presets and the 6-Axis Control Benchmark."""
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
<title>Tape Deck · 6 维控制力 &amp; 36 预设质检试听室</title>
<style>
  :root {{ --bg:#080c14; --card:#101726; --border:#1f2d45; --text:#e6edf7; --muted:#8fa3be; --accent:#38bdf8; --ok:#22c55e; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:ui-sans-serif,system-ui,-apple-system,sans-serif; background:var(--bg); color:var(--text); line-height:1.5; }}
  header {{ padding:28px 32px; border-bottom:1px solid var(--border); background:radial-gradient(ellipse at 20% 0%, #102a45, #080c14 70%); }}
  h1 {{ margin:0 0 8px; font-size:24px; }}
  .stats {{ display:flex; flex-wrap:wrap; gap:12px; margin-top:14px; }}
  .stat {{ background:var(--card); border:1px solid var(--border); border-radius:10px; padding:10px 14px; font-size:13px; }}
  .stat b {{ font-size:18px; color:var(--ok); margin-right:6px; }}
  main {{ max-width:1420px; margin:0 auto; padding:24px; }}
  .filters {{ display:flex; flex-wrap:wrap; gap:8px; margin-bottom:20px; }}
  .pill {{ background:var(--card); color:var(--text); border:1px solid var(--border); border-radius:999px; padding:6px 14px; cursor:pointer; font-size:13px; }}
  .pill.active {{ background:var(--accent); color:#04101c; border-color:var(--accent); font-weight:700; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(390px,1fr)); gap:16px; }}
  .card {{ background:var(--card); border:1px solid var(--border); border-radius:14px; padding:16px; display:flex; flex-direction:column; gap:10px; }}
  .row {{ display:flex; justify-content:space-between; align-items:center; gap:8px; }}
  .badge {{ font-size:12px; padding:2px 8px; border-radius:999px; background:#19273c; color:var(--accent); font-weight:700; }}
  .badge.ok {{ background:#0d2c1b; color:#4ade80; }}
  audio {{ width:100%; height:36px; }}
  .meta {{ font-size:12px; color:var(--muted); display:flex; flex-wrap:wrap; gap:8px; }}
  details {{ font-size:12px; color:var(--muted); background:#0a101c; border:1px solid #1d283a; border-radius:8px; padding:8px 10px; }}
  summary {{ cursor:pointer; color:var(--text); font-weight:600; }}
  pre {{ white-space:pre-wrap; word-break:break-word; margin:6px 0 0; font-family:ui-monospace,monospace; font-size:11.5px; color:#cbd5e1; }}
  section {{ margin-top:34px; }}
</style>
</head>
<body>
<header>
  <h1>Tape Deck · 全项目 6 维控制力 &amp; 36 预设质检试听室</h1>
  <div style="color:var(--muted);font-size:14px;">ACE-Music-V1-Flash 本地 GPU 实测 · 乐器/动机/调式/情感/速度/混音 6 轴控制消融 · 双语提示词</div>
  <div class="stats" id="stats"></div>
</header>
<main>
  <section style="margin-top:0;">
    <h2>6 维提示词控制力专项打分（Control Effectiveness Benchmark）</h2>
    <div class="grid" id="ablations"></div>
  </section>
  <section>
    <h2>36 种大师预设实测试听库</h2>
    <div class="filters" id="filters"></div>
    <div class="grid" id="grid"></div>
  </section>
</main>
<script>
const DATA = {payload_json};
let activeCat = 'all';

function renderStats() {{
  const s = DATA.summary;
  const ca = s.catalog_audit || {{}};
  document.getElementById('stats').innerHTML = `
    <div class="stat"><b>${{s.overall_score}}</b>/ 100 综合验收分</div>
    <div class="stat"><b>${{ca.score || 100}}</b>乐器与选项库静态质检</div>
    <div class="stat"><b>${{s.ablation_avg_score}}</b>6 维控制力均分 (${{s.ablation_pass_count}}/${{s.ablation_count}})</div>
    <div class="stat"><b>${{s.preset_avg_score}}</b>36 预设均分 (${{s.preset_pass_count}}/${{s.preset_count}} 达标)</div>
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
          <div style="font-size:12px;color:var(--muted);">${{p.name.en}} · <code>${{p.ensemble_id || p.id}}</code></div>
        </div>
        <span class="badge ok">QA ${{p.total_score}} (${{p.grade}})</span>
      </div>
      <div class="meta">
        <span>${{p.requested.bpm}} BPM</span>
        <span>${{p.requested.keyscale}}</span>
        <span>质心 ${{p.audio_metrics.spectral_centroid_hz}} Hz</span>
        <span>宽场 ${{p.audio_metrics.stereo_width}}</span>
      </div>
      <audio controls preload="none" src="${{p.audio_url}}"></audio>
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
        <div style="font-weight:700;font-size:14px;">${{ab.title['zh-CN']}}</div>
        <span class="badge ok">${{ab.passed ? 'PASS' : 'FAIL'}} · ${{ab.score}}</span>
      </div>
      <div style="font-size:12px;color:var(--muted);">${{ab.summary}}</div>
      ${{ab.cases.map(c => `
        <div style="border-top:1px solid #1f2b3e;padding-top:8px;">
          <div class="row" style="font-size:11.5px;">
            <span><code>${{c.id}}</code> · ${{c.planned.bpm}} BPM / ${{c.planned.keyscale}} / 质心 ${{c.audio_metrics.spectral_centroid_hz}} Hz</span>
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
