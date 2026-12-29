"""Objective 100-Point QA Standard for Built-In Instrument Recognition & Fine-Grained Style Reverse.

Evaluates the default local CPU pipeline (`local-tagger`: PANNs MobileNetV2 ONNX + Layer-1 MIR,
with zero-dependency built-in acoustic fallback) across a 14-track multi-genre ground-truth suite
bundled under `examples/showcase/audio/`:
  - Axis A (35 pts): Instrument Family Recall / Precision / F1 + Forbidden False-Positive Guard
  - Axis B (25 pts): Acoustic Anchor Accuracy (BPM 13 pts + Key/Scale/Relative-Key 12 pts)
  - Axis C (20 pts): Fine-Grained Style & Genre Discrimination (Top-1 / Top-3 + Hard-Pair Guards)
  - Axis D (20 pts): Prompt Lint (10 pts) + Heard Instrument Coverage in Reversed Prompt (10 pts)

Run via CLI: `./tape-deck qa check-reverse [--json]`
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .qa_gate import lint_prompt_and_recipe, resolve_qa_root
from .style_reverse import (
    DEFAULT_REVERSE_ENABLED,
    DEFAULT_REVERSE_PRIORITY,
    analyze_reference_audio,
)

# Canonical instrument families used for objective Precision / Recall / F1 scoring
INSTRUMENT_FAMILY_PATTERNS: dict[str, tuple[str, ...]] = {
    "chip": (
        "8-bit", "16-bit", "chiptune", "square-wave", "pulse-wave", "triangle-wave",
        "nes", "vrc6", "lfsr", "console chip", "snes",
    ),
    "piano": (
        "piano", "dx7", "rhodes", "wurlitzer", "keyboard", "organ", "clavinet",
        "harpsichord", "accordion", "celesta",
    ),
    "guitar": ("guitar", "strat", "wah-wah"),
    "bass": ("bass", "808", "reese", "contrabass", "sub-bass", "tuba"),
    "drums": (
        "drums", "drum", "snare", "kick", "hi-hat", "cymbal", "timpani", "taiko",
        "percussion", "rimshot", "brush", "handclap", "tambourine", "boom-bap",
    ),
    "brass": ("brass", "horn", "trumpet", "trombone"),
    "sax": ("sax", "saxophone"),
    "strings": ("string", "violin", "cello", "viola", "orchestra", "pizzicato"),
    "woodwind": ("flute", "dizi", "shakuhachi", "clarinet", "oboe", "harmonica", "xiao", "woodwind"),
    "plucked-folk": ("guzheng", "zither", "harp", "koto", "shamisen", "banjo", "ukulele", "mandolin", "sitar", "erhu"),
    "synth": ("synth", "pad", "juno", "moog", "arpeggio", "arp", "sawtooth", "analog", "polyphonic"),
    "mallet": ("marimba", "vibraphone", "glockenspiel", "xylophone"),
}

# Relative major <-> minor key pairs (share identical 7-note pitch-class sets)
_RELATIVE_KEY_PAIRS: set[frozenset[str]] = {
    frozenset({"C major", "A minor"}),
    frozenset({"G major", "E minor"}),
    frozenset({"D major", "B minor"}),
    frozenset({"A major", "F# minor"}),
    frozenset({"E major", "C# minor"}),
    frozenset({"B major", "G# minor"}),
    frozenset({"F major", "D minor"}),
    frozenset({"B♭ major", "G minor"}),
    frozenset({"E♭ major", "C minor"}),
    frozenset({"A♭ major", "F minor"}),
    frozenset({"D♭ major", "B♭ minor"}),
    frozenset({"G♭ major", "E♭ minor"}),
}

# 14-Track Ground-Truth Multi-Genre Benchmark (Instrumental + EN/ZH Vocal + Film SFX)
# Every ground-truth BPM and key matches `examples/showcase/catalog.json` exactly.
REVERSE_BENCHMARK_CASES: list[dict[str, Any]] = [
    {
        "id": "bench-01-8bit-bgm",
        "audio_file": "01_8bit-bgm_generic.mp3",
        "genre_label": "8-bit Chiptune",
        "gt_bpm": 128,
        "gt_key": "C major",
        "expected_categories": ["game-retro"],
        "expected_preset_ids": ["01-8bit-virtuoso", "02-8bit-twilight-town", "03-8bit-boss-battle", "04-16bit-snes-fantasy", "61-8bit-nes-pure-chip"],
        "expected_families": ["chip", "drums"],
        "allowed_families": ["chip", "drums", "bass", "synth"],
        "forbidden_families": ["sax", "woodwind", "plucked-folk"],
        "expect_vocal": False,
    },
    {
        "id": "bench-02-lofi-chill",
        "audio_file": "02_lofi-chill_ambient.mp3",
        "genre_label": "Lo-fi Chillhop",
        "gt_bpm": 64,
        "gt_key": "F major",
        "expected_categories": ["lofi-chill", "jazz-folk-acoustic"],
        "expected_families": ["piano", "bass"],
        "allowed_families": ["piano", "bass", "drums", "guitar", "synth", "mallet"],
        "forbidden_families": ["chip", "brass"],
        "expect_vocal": False,
    },
    {
        "id": "bench-03-cyberpunk-synthwave",
        "audio_file": "03_cyberpunk-synthwave_ambient.mp3",
        "genre_label": "Cyberpunk Synthwave",
        "gt_bpm": 94,
        "gt_key": "D minor",
        "expected_categories": ["world-electronic-ambient", "game-bgm", "game-retro"],
        "expected_preset_ids": ["34-cyberpunk-synthwave", "43-synthwave-outrun-highway", "05-cyber-stealth-bgm"],
        "expected_families": ["synth", "drums"],
        "allowed_families": ["synth", "drums", "bass", "guitar", "piano", "brass"],
        "forbidden_families": ["woodwind", "plucked-folk"],
        "expect_vocal": False,
    },
    {
        "id": "bench-04-cinematic-orchestral",
        "audio_file": "04_cinematic-orchestral_ambient.mp3",
        "genre_label": "Cinematic Orchestral",
        "gt_bpm": 70,
        "gt_key": "A minor",
        "expected_categories": ["orchestral-cinema"],
        "expected_families": ["strings"],
        "allowed_families": ["strings", "brass", "piano", "plucked-folk", "woodwind", "drums", "synth", "bass"],
        "forbidden_families": ["chip"],
        "expect_vocal": False,
    },
    {
        "id": "bench-05-cafe-jazz",
        "audio_file": "05_cafe-jazz_generic.mp3",
        "genre_label": "Café Jazz Trio",
        "gt_bpm": 92,
        "gt_key": "B♭ major",
        "expected_categories": ["jazz-folk-acoustic", "lofi-chill"],
        "expected_preset_ids": ["25-cafe-jazz-trio", "26-midnight-cool-jazz", "09-jazzhop-vinyl-groove"],
        "expected_families": ["piano", "bass", "drums"],
        "allowed_families": ["piano", "bass", "drums", "guitar", "sax", "brass", "mallet", "plucked-folk"],
        "forbidden_families": ["chip", "synth"],
        "expect_vocal": False,
    },
    {
        "id": "bench-06-guofeng-traditional",
        "audio_file": "06_guofeng-traditional_generic.mp3",
        "genre_label": "Chinese Guofeng",
        "gt_bpm": 76,
        "gt_key": "D major",
        "expected_categories": ["world-electronic-ambient"],
        "expected_preset_ids": ["31-guofeng-classic-ensemble", "32-guofeng-zen-courtyard", "33-japanese-zen-shakuhachi"],
        "expected_families": ["woodwind", "plucked-folk"],
        "allowed_families": ["woodwind", "plucked-folk", "strings", "drums", "piano", "bass"],
        "forbidden_families": ["chip", "synth", "sax"],
        "expect_vocal": False,
    },
    {
        "id": "bench-07-acoustic-folk",
        "audio_file": "07_acoustic-folk_generic.mp3",
        "genre_label": "Acoustic Folk",
        "gt_bpm": 96,
        "gt_key": "G major",
        "expected_categories": ["jazz-folk-acoustic", "lofi-chill"],
        "expected_preset_ids": ["28-acoustic-folk-fingerstyle", "29-forest-cabin-ambient-folk", "27-bossa-nova-sunset", "12-lofi-guitar-cafe"],
        "expected_families": ["guitar"],
        "allowed_families": ["guitar", "plucked-folk", "bass", "drums", "piano", "strings", "woodwind"],
        "forbidden_families": ["chip", "synth", "brass"],
        "expect_vocal": False,
    },
    {
        "id": "bench-08-space-ambient",
        "audio_file": "08_space-ambient_generic.mp3",
        "genre_label": "Deep Space Ambient",
        "gt_bpm": 68,
        "gt_key": "E minor",
        "expected_categories": ["world-electronic-ambient", "orchestral-cinema", "lofi-chill"],
        "expected_families": ["synth"],
        "allowed_families": ["synth", "strings", "piano", "bass", "mallet", "guitar", "brass", "drums"],
        "forbidden_families": ["sax", "plucked-folk"],
        "expect_vocal": False,
    },
    {
        "id": "bench-09-vocal-synthpop",
        "audio_file": "09-vocal-synthpop-en.mp3",
        "genre_label": "Vocal Synth-Pop (EN)",
        "gt_bpm": 118,
        "gt_key": "A major",
        "expected_categories": ["pop-rock-vocal"],
        "expected_preset_ids": ["20-synthpop-vocal-en", "19-modern-pop-groove"],
        "expected_families": ["synth", "drums"],
        "allowed_families": ["synth", "drums", "bass", "piano", "guitar", "brass", "strings"],
        "forbidden_families": ["woodwind", "plucked-folk"],
        "expect_vocal": True,
    },
    {
        "id": "bench-10-outrun-synthwave",
        "audio_file": "43_synthwave-outrun-highway.mp3",
        "genre_label": "80s Outrun Synthwave",
        "gt_bpm": 116,
        "gt_key": "A minor",
        "expected_categories": ["world-electronic-ambient"],
        "expected_preset_ids": ["43-synthwave-outrun-highway", "34-cyberpunk-synthwave"],
        "expected_families": ["synth", "bass", "drums"],
        "allowed_families": ["synth", "bass", "drums", "brass", "guitar", "piano"],
        "forbidden_families": ["woodwind", "plucked-folk"],
        "expect_vocal": False,
    },
    {
        "id": "bench-11-citypop-v2",
        "audio_file": "44_citypop-tokyo-sunset.mp3",
        "genre_label": "80s Tokyo CityPop v2",
        "gt_bpm": 112,
        "gt_key": "F major",
        "expected_categories": ["pop-rock-vocal"],
        "expected_preset_ids": ["44-citypop-tokyo-sunset"],
        "expected_families": ["sax", "brass", "piano", "guitar", "bass", "drums"],
        "allowed_families": ["sax", "brass", "piano", "guitar", "bass", "drums", "strings", "synth"],
        "forbidden_families": ["chip", "woodwind", "plucked-folk"],
        "expect_vocal": False,
    },
    {
        "id": "bench-12-retro-funk",
        "audio_file": "45_retro-groove-funk.mp3",
        "genre_label": "Retro Groove Funk",
        "gt_bpm": 106,
        "gt_key": "E minor",
        "expected_categories": ["pop-rock-vocal"],
        "expected_preset_ids": ["45-retro-groove-funk"],
        "expected_families": ["guitar", "bass", "drums", "brass"],
        "allowed_families": ["guitar", "bass", "drums", "brass", "piano", "sax", "synth"],
        "forbidden_families": ["chip", "woodwind", "plucked-folk"],
        "expect_vocal": False,
    },
    {
        "id": "bench-13-vocal-guofeng-zh",
        "audio_file": "10-vocal-guofeng-zh.mp3",
        "genre_label": "Chinese Vocal Guofeng (ZH)",
        "gt_bpm": 76,
        "gt_key": "G major",
        "expected_categories": ["pop-rock-vocal", "world-electronic-ambient"],
        "expected_preset_ids": ["21-guofeng-vocal-zh", "31-guofeng-classic-ensemble", "32-guofeng-zen-courtyard"],
        "expected_families": ["woodwind", "plucked-folk"],
        "allowed_families": ["woodwind", "plucked-folk", "strings", "piano", "bass", "drums"],
        "forbidden_families": ["chip", "synth", "sax"],
        "expect_vocal": True,
    },
    {
        "id": "bench-14-sfx-cinema-boom",
        "audio_file": "37-sfx-cinema-boom-braam.mp3",
        "genre_label": "Film SFX Impact Boom",
        "expect_sfx": True,
        "expected_categories": ["sfx-cinema-film"],
        "expected_families": [],
        "allowed_families": [],
        "forbidden_families": [],
        "expect_vocal": False,
    },
]


def extract_instrument_families(text_items: list[str] | str) -> set[str]:
    """Map instrument phrases or prompt text to canonical instrument family IDs."""
    blob = (
        " ".join(str(x) for x in text_items).lower()
        if isinstance(text_items, list)
        else str(text_items or "").lower()
    )
    # Strip explicit negations (e.g. "no drums", "drumless", "no percussion") so they don't count as detected
    blob = re.sub(r"\b(?:no|without|zero)\s+[a-z0-9\-\s]{1,22}", " ", blob)
    blob = blob.replace("drumless", " ")
    found: set[str] = set()
    for fam, patterns in INSTRUMENT_FAMILY_PATTERNS.items():
        for pat in patterns:
            if len(pat) <= 4:
                if re.search(rf"\b{re.escape(pat)}\b", blob):
                    found.add(fam)
                    break
            elif pat in blob:
                found.add(fam)
                break
    return found


def _extract_case_profiles(result: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Extract normalized modal_profile and spectral_profile for transparent benchmark reporting."""
    raw_modal = result.get("modal_profile") if isinstance(result.get("modal_profile"), dict) else {}
    primary_mode = raw_modal.get("primary_mode") or result.get("suggested_mode")
    lift_pct = raw_modal.get("lift_pct")
    modal_profile = {
        "primary_mode": str(primary_mode) if primary_mode else None,
        "lift_pct": round(float(lift_pct), 2) if isinstance(lift_pct, (int, float)) else None,
    }

    raw_spec = result.get("spectral_profile") if isinstance(result.get("spectral_profile"), dict) else {}
    res_metrics = result.get("metrics") if isinstance(result.get("metrics"), dict) else {}
    mid_pct = raw_spec.get("mid_pct")
    if not isinstance(mid_pct, (int, float)) and isinstance(res_metrics.get("mid_band_ratio"), (int, float)):
        mid_pct = round(float(res_metrics["mid_band_ratio"]) * 100.0, 1)
    balance_label = raw_spec.get("balance_label")
    spectral_profile = {
        "balance_label": str(balance_label) if balance_label else None,
        "mid_pct": round(float(mid_pct), 1) if isinstance(mid_pct, (int, float)) else None,
    }
    return modal_profile, spectral_profile


def score_reverse_benchmark_case(
    case: dict[str, Any],
    result: dict[str, Any],
) -> dict[str, Any]:
    """Score a single Style Reverse + Instrument Recognition result on the 100-point QA rubric."""
    modal_profile, spectral_profile = _extract_case_profiles(result)
    if case.get("expect_sfx"):
        is_sfx_mode = str(result.get("recommended_mode") or "").lower() == "sfx"
        top_presets = list(result.get("top_presets") or [])
        top1_pid = str(top_presets[0]["preset_id"]) if top_presets else ""
        top1_cat = str(top_presets[0]["category"]) if top_presets else ""
        prompt_en = str(result.get("prompt_en") or "")
        lint = lint_prompt_and_recipe(
            prompt_en,
            lyrics="",
            duration=float(result.get("duration_seconds") or 4.0),
            creation_mode="sfx",
        )
        s_inst = 35.0 if is_sfx_mode else 0.0
        s_anchors = 25.0 if (is_sfx_mode and float(result.get("duration_seconds") or 0.0) <= 10.0) else 10.0
        s_style = 20.0 if top1_cat == "sfx-cinema-film" else 0.0
        s_prompt = round(20.0 * min(1.0, float(lint["score"]) / 100.0), 1)
        total = round(s_inst + s_anchors + s_style + s_prompt, 1)
        grade = "S" if total >= 95 else ("A" if total >= 90 else ("B" if total >= 80 else ("C" if total >= 70 else "F")))
        return {
            "id": case["id"],
            "genre_label": case["genre_label"],
            "audio_file": case["audio_file"],
            "analyzer": result.get("analyzer"),
            "tagger_engine": result.get("tagger_engine"),
            "total_score": total,
            "grade": grade,
            "vocal_profile_ok": True,
            "modal_profile": modal_profile,
            "spectral_profile": spectral_profile,
            "breakdown": {
                "instrument_f1_35": s_inst,
                "acoustic_anchors_25": s_anchors,
                "style_discrimination_20": s_style,
                "prompt_fidelity_20": s_prompt,
            },
            "details": {
                "bpm": "SFX (n/a)",
                "key": "SFX (n/a)",
                "top1_preset": f"{top1_pid} ({top_presets[0]['similarity']}%)" if top_presets else "",
                "detected_families": ["sfx"] if is_sfx_mode else [],
                "expected_families": ["sfx"],
                "forbidden_hits": [],
                "f1": 1.0 if is_sfx_mode else 0.0,
                "vocal_detected": False,
                "vocal_profile_ok": True,
                "detected_genres": ["sfx-cinema-film"] if is_sfx_mode else [],
                "detected_moods": [],
                "lint_score": lint["score"],
            },
        }

    expected_fams = set(case.get("expected_families") or [])
    allowed_fams = set(case.get("allowed_families") or expected_fams) | expected_fams
    forbidden_fams = set(case.get("forbidden_families") or [])

    det_inst_list = list(result.get("detected_instruments") or [])
    det_fams = extract_instrument_families(det_inst_list)
    prompt_en = str(result.get("prompt_en") or "")
    prompt_fams = extract_instrument_families(prompt_en)

    # --- Axis A (35 pts): Instrument Recognition F1 + Forbidden Guard ---
    tp = len(det_fams & expected_fams)
    recall = tp / max(1, len(expected_fams))
    # Precision credits any detected family that belongs to expected or musically valid allowed families
    valid_det = len(det_fams & allowed_fams)
    precision = valid_det / max(1, len(det_fams)) if det_fams else 0.0
    f1 = (2.0 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    forbidden_hits = sorted(det_fams & forbidden_fams)
    s_inst = max(0.0, round(35.0 * f1 - 6.0 * len(forbidden_hits), 1))

    # Vocal bonus/penalty & vocal_profile diagnostic when neural ONNX tagger is active
    vocal_info = result.get("vocal_detection") or {}
    vocal_hit = bool(vocal_info.get("has_vocals"))
    vocal_profile = vocal_info.get("profile") if isinstance(vocal_info.get("profile"), dict) else None
    if result.get("tagger_engine") == "onnx-panns":
        if case.get("expect_vocal"):
            if not vocal_hit:
                s_inst = max(0.0, round(s_inst - 4.0, 1))
            vocal_profile_ok = bool(vocal_hit and vocal_profile)
        else:
            if vocal_hit:
                s_inst = max(0.0, round(s_inst - 4.0, 1))
            vocal_profile_ok = not vocal_hit
    else:
        vocal_profile_ok = not bool(case.get("expect_vocal"))

    # --- Axis B (25 pts): Acoustic Anchors (BPM 13 + Key/Scale 12) ---
    gt_bpm = float(case["gt_bpm"])
    det_bpm = float(result.get("bpm") or 0)
    bpm_diff = abs(det_bpm - gt_bpm)
    oct_diff = min(abs(det_bpm * 2.0 - gt_bpm), abs(det_bpm * 0.5 - gt_bpm))
    if bpm_diff <= 4.0:
        s_bpm = 13.0
    elif bpm_diff <= 8.0:
        s_bpm = 11.0
    elif oct_diff <= 6.0:
        s_bpm = 9.5
    else:
        s_bpm = max(0.0, round(13.0 - bpm_diff * 0.25, 1))

    gt_key = str(case["gt_key"]).strip()
    det_key = str(result.get("key_label") or "").strip()
    gt_scale = "minor" if "minor" in gt_key.lower() else "major"
    det_scale = str(result.get("key_scale") or ("minor" if "minor" in det_key.lower() else "major")).lower()
    if det_key.lower() == gt_key.lower():
        s_key = 12.0
    elif frozenset({gt_key, det_key}) in _RELATIVE_KEY_PAIRS:
        s_key = 10.0
    elif det_scale == gt_scale:
        s_key = 9.5
    else:
        s_key = 5.0
    s_anchors = round(s_bpm + s_key, 1)

    # --- Axis C (20 pts): Fine-Grained Style & Genre Discrimination ---
    top_presets = list(result.get("top_presets") or [])
    exp_cats = set(case.get("expected_categories") or [])
    exp_pids = set(case.get("expected_preset_ids") or [])
    top1_pid = str(top_presets[0]["preset_id"]) if top_presets else ""
    top1_cat = str(top_presets[0]["category"]) if top_presets else ""
    top3_pids = {str(p["preset_id"]) for p in top_presets}
    top3_cats = {str(p["category"]) for p in top_presets}

    if exp_pids:
        if top1_pid in exp_pids:
            s_style = 20.0
        elif top3_pids & exp_pids:
            s_style = 15.0
        elif top1_cat in exp_cats:
            s_style = 12.0
        else:
            s_style = 0.0
    else:
        if top1_cat in exp_cats:
            s_style = 20.0
        elif top3_cats & exp_cats:
            s_style = 14.0
        else:
            s_style = 0.0

    # --- Axis D (20 pts): Prompt Lint (10) + Expected Instrument Coverage in Prompt (10) ---
    lint = lint_prompt_and_recipe(
        prompt_en,
        lyrics=str(result.get("suggested_lyrics") or ""),
        duration=float(result.get("recommended_duration") or 90),
        creation_mode="instrumental",
        bpm=int(result.get("bpm") or 110),
        keyscale=det_key or None,
    )
    s_lint = round(10.0 * min(1.0, float(lint["score"]) / 100.0), 1)
    prompt_cov = len(prompt_fams & expected_fams) / max(1, len(expected_fams))
    s_cov = round(10.0 * prompt_cov, 1)
    s_prompt = round(s_lint + s_cov, 1)

    total = round(s_inst + s_anchors + s_style + s_prompt, 1)
    grade = "S" if total >= 95 else ("A" if total >= 90 else ("B" if total >= 80 else ("C" if total >= 70 else "F")))

    return {
        "id": case["id"],
        "genre_label": case["genre_label"],
        "audio_file": case["audio_file"],
        "analyzer": result.get("analyzer"),
        "tagger_engine": result.get("tagger_engine"),
        "total_score": total,
        "grade": grade,
        "vocal_profile_ok": vocal_profile_ok,
        "modal_profile": modal_profile,
        "spectral_profile": spectral_profile,
        "breakdown": {
            "instrument_f1_35": s_inst,
            "acoustic_anchors_25": s_anchors,
            "style_discrimination_20": s_style,
            "prompt_fidelity_20": s_prompt,
        },
        "details": {
            "bpm": f"{det_bpm:.0f} (gt={gt_bpm:.0f})",
            "key": f"{det_key} (gt={gt_key})",
            "top1_preset": f"{top1_pid} ({top_presets[0]['similarity']}%)" if top_presets else "",
            "detected_families": sorted(det_fams),
            "expected_families": sorted(expected_fams),
            "forbidden_hits": forbidden_hits,
            "f1": round(f1, 3),
            "vocal_detected": vocal_hit,
            "vocal_profile_ok": vocal_profile_ok,
            "detected_genres": [g["key"] for g in (result.get("detected_genres") or [])[:4]],
            "detected_moods": [m["key"] for m in (result.get("detected_moods") or [])[:2]],
            "lint_score": lint["score"],
        },
    }


def run_reverse_qa_benchmark(
    root: Path | None = None,
    *,
    models_dir: Path | None = None,
    require_onnx: bool | None = None,
    allow_fallback: bool = False,
) -> dict[str, Any]:
    """Run the 14-track built-in default (`local-tagger`) Instrument & Style Reverse QA benchmark."""
    repo_root = resolve_qa_root(root)
    audio_dir = repo_root / "examples" / "showcase" / "audio"
    resolved_models = models_dir if models_dir is not None else (repo_root / "models")
    eff_require_onnx = False if allow_fallback else (bool(require_onnx) if require_onnx is not None else True)

    default_pipeline = {
        "priority": list(DEFAULT_REVERSE_PRIORITY),
        "enabled": dict(DEFAULT_REVERSE_ENABLED),
        "cli_id": "auto",
        "multimodal_config": {},
    }

    rows: list[dict[str, Any]] = []
    missing_files: list[str] = []
    errors: list[str] = []
    onnx_active_count = 0
    non_onnx_music_ids: list[str] = []
    expected_music_cases = sum(1 for c in REVERSE_BENCHMARK_CASES if not c.get("expect_sfx"))

    for case in REVERSE_BENCHMARK_CASES:
        ap = audio_dir / case["audio_file"]
        if not ap.is_file():
            missing_files.append(str(ap))
            continue
        res = analyze_reference_audio(ap, pipeline_config=default_pipeline, models_dir=resolved_models)
        if not case.get("expect_sfx"):
            if res.get("tagger_engine") == "onnx-panns":
                onnx_active_count += 1
            else:
                non_onnx_music_ids.append(str(case["id"]))
        rows.append(score_reverse_benchmark_case(case, res))

    avg_score = round(sum(r["total_score"] for r in rows) / max(1, len(rows)), 2)
    min_score = round(min((r["total_score"] for r in rows), default=0.0), 1)
    top1_hits = sum(1 for r in rows if r["breakdown"]["style_discrimination_20"] >= 20.0)
    avg_f1 = round(sum(r["details"]["f1"] for r in rows) / max(1, len(rows)), 3)
    total_forbidden = sum(len(r["details"]["forbidden_hits"]) for r in rows)

    using_onnx = onnx_active_count > 0
    onnx_full_coverage = onnx_active_count == expected_music_cases and not non_onnx_music_ids
    if eff_require_onnx and not onnx_full_coverage:
        missed = ", ".join(non_onnx_music_ids[:4]) + ("..." if len(non_onnx_music_ids) > 4 else "")
        errors.append(
            f"--require-onnx failed: only {onnx_active_count}/{expected_music_cases} music tracks ran with onnx-panns "
            f"(fallback/missing: {missed or 'missing audio files'}; verify onnxruntime, numpy, and panns_mnv2.onnx in '{resolved_models}')."
        )

    strict_onnx_mode = using_onnx or eff_require_onnx
    threshold = 88.0 if strict_onnx_mode else 80.0
    passed = (
        not missing_files
        and not errors
        and len(rows) == len(REVERSE_BENCHMARK_CASES)
        and avg_score >= threshold
        and (min_score >= 75.0 if strict_onnx_mode else True)
        and total_forbidden <= (1 if strict_onnx_mode else 2)
    )

    return {
        "passed": passed,
        "engine_mode": "onnx-panns+mir" if using_onnx else "builtin-acoustic+mir",
        "require_onnx": bool(eff_require_onnx),
        "allow_fallback": bool(allow_fallback),
        "onnx_music_coverage": f"{onnx_active_count}/{expected_music_cases}",
        "threshold": threshold,
        "average_score": avg_score,
        "min_score": min_score,
        "avg_instrument_f1": avg_f1,
        "top1_style_hits": f"{top1_hits}/{len(rows)}",
        "forbidden_false_positives": total_forbidden,
        "missing_files": missing_files,
        "errors": errors,
        "cases": rows,
    }


def score_audio_reverse_fidelity(
    ref_analysis: dict[str, Any],
    gen_analysis: dict[str, Any],
) -> dict[str, Any]:
    """Score audio-to-audio fidelity (0..100) between a reference track and a reversed clone."""
    r_bpm = float(ref_analysis.get("bpm") or 0)
    g_bpm = float(gen_analysis.get("bpm") or 0)
    b_diff = abs(g_bpm - r_bpm)
    b_oct = min(abs(g_bpm * 2.0 - r_bpm), abs(g_bpm * 0.5 - r_bpm))
    if b_diff <= 4.0:
        s_bpm = 25.0
    elif b_diff <= 8.0:
        s_bpm = 21.0
    elif b_oct <= 6.0:
        s_bpm = 18.0
    else:
        s_bpm = max(0.0, round(25.0 - b_diff * 0.45, 1))

    r_key = str(ref_analysis.get("key_label") or "").strip()
    g_key = str(gen_analysis.get("key_label") or "").strip()
    r_scale = str(ref_analysis.get("key_scale") or "").lower()
    g_scale = str(gen_analysis.get("key_scale") or "").lower()
    if r_key.lower() == g_key.lower():
        s_key = 20.0
    elif frozenset({r_key, g_key}) in _RELATIVE_KEY_PAIRS:
        s_key = 17.5
    elif r_scale == g_scale:
        s_key = 15.0
    else:
        s_key = 8.0

    rm = ref_analysis.get("metrics") or {}
    gm = gen_analysis.get("metrics") or {}
    r_cent = float(rm.get("spectral_centroid_hz") or 1500.0)
    g_cent = float(gm.get("spectral_centroid_hz") or 1500.0)
    cent_ratio = abs(g_cent - r_cent) / max(600.0, r_cent)
    s_spec = round(max(0.0, 20.0 * (1.0 - min(1.0, cent_ratio * 0.85))), 1)

    r_on = float(rm.get("onset_density_hz") or 2.0)
    g_on = float(gm.get("onset_density_hz") or 2.0)
    on_diff = abs(g_on - r_on)
    s_rhy = round(max(0.0, 20.0 * (1.0 - min(1.0, on_diff / max(2.2, r_on * 0.9)))), 1)

    r_w = float(rm.get("stereo_width") or 0.15)
    g_w = float(gm.get("stereo_width") or 0.15)
    r_cr = float(rm.get("crest_factor_db") or 14.0)
    g_cr = float(gm.get("crest_factor_db") or 14.0)
    w_pen = min(7.5, abs(g_w - r_w) * 18.0)
    cr_pen = min(7.5, max(0.0, abs(g_cr - r_cr) - 1.5) * 1.1)
    s_space = round(max(0.0, 15.0 - w_pen - cr_pen), 1)

    total = round(s_bpm + s_key + s_spec + s_rhy + s_space, 1)
    grade = "S" if total >= 95 else ("A" if total >= 90 else ("B" if total >= 80 else ("C" if total >= 70 else "F")))
    return {
        "fidelity_score": total,
        "grade": grade,
        "breakdown": {
            "bpm_25": s_bpm,
            "key_20": s_key,
            "spectral_20": s_spec,
            "rhythm_20": s_rhy,
            "space_dynamics_15": s_space,
        },
    }


def format_reverse_qa_summary(report: dict[str, Any]) -> str:
    status = "PASS" if report["passed"] else "FAIL"
    onnx_cov = report.get("onnx_music_coverage")
    cov_str = f", onnx={onnx_cov}" if onnx_cov else ""
    lines = [
        f"[QA Reverse & Instrument Gate] {status} — Avg {report['average_score']}/100 "
        f"(min={report['min_score']}, threshold>={report['threshold']}, "
        f"engine={report['engine_mode']}{cov_str}, Top-1={report['top1_style_hits']}, "
        f"F1={report['avg_instrument_f1']}, forbidden_FP={report['forbidden_false_positives']})",
    ]
    for mf in report.get("missing_files") or []:
        lines.append(f"  MISSING: {mf}")
    for err in report.get("errors") or []:
        lines.append(f"  ERROR: {err}")
    for r in report["cases"]:
        b = r["breakdown"]
        d = r["details"]
        lines.append(
            f"  [{r['grade']}] {r['id']:<28} {r['total_score']:>5.1f} | "
            f"Inst={b['instrument_f1_35']:>4.1f} Anch={b['acoustic_anchors_25']:>4.1f} "
            f"Style={b['style_discrimination_20']:>4.1f} Prompt={b['prompt_fidelity_20']:>4.1f} | "
            f"Top1={d['top1_preset']} | BPM={d['bpm']} | Genres={d['detected_genres'][:3]}"
        )
    return "\n".join(lines)
