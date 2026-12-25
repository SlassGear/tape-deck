"""Segmented multi-section generation and beat-aligned equal-power crossfade stitching.

Renders each musical stage independently on ACE-Music-V1-Flash with a dedicated,
non-contradictory section prompt (and optionally a matching per-section ABC motif slice)
under identical BPM, key/scale, time signature, and global style DNA, then stitches all
segments cleanly on exact musical bar boundaries with equal-power (cos/sin) crossfades,
gentle RMS loudness continuity, soft peak limiting, and objective seam continuity metrics.
"""

from __future__ import annotations

import array
import json
import math
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path
from typing import Any, Callable

from .catalog_v4 import _estimate_abc_score_bars
from .client import SUPPORTED_AUDIO_FORMATS, AceMusicManager, windows_no_window_kwargs

_SPECIAL_MARKER_RE = re.compile(r"</?think>|<\|[^|]*\|>", re.IGNORECASE)


def _sanitize_bracket_text(text: str) -> str:
    """Collapse newlines/whitespace, neutralize brackets, and strip reserved ACE-Music markers."""
    cleaned = _SPECIAL_MARKER_RE.sub(" ", str(text or ""))
    cleaned = cleaned.replace("[", "(").replace("]", ")")
    return " ".join(cleaned.split())

DEFAULT_BPM = 118
DEFAULT_KEYSCALE = "D minor"
DEFAULT_TIMESIGNATURE = 4
DEFAULT_DURATION_SECONDS = 90.0
BASE_LOUDNESS_DBFS = -16.0
MAX_GAIN_SWING_DB = 4.0
SOFT_CLIP_THRESHOLD = 0.95
SOFT_CLIP_CEILING = 0.985

DEFAULT_SIX_STAGES: tuple[dict[str, Any], ...] = (
    {
        "id": "stg-1",
        "tag": "Intro",
        "enabled": True,
        "blocks": [],
        "customCue": "sparse atmospheric opening motif without heavy drums",
    },
    {
        "id": "stg-2",
        "tag": "Verse",
        "enabled": True,
        "blocks": [],
        "customCue": "steady rhythmic pulse establishing the primary melody",
    },
    {
        "id": "stg-3",
        "tag": "Pre-Chorus",
        "enabled": True,
        "blocks": [],
        "customCue": "rising harmonic tension and building momentum",
    },
    {
        "id": "stg-4",
        "tag": "Chorus",
        "enabled": True,
        "blocks": [],
        "customCue": "full ensemble peak energy and soaring central hook",
    },
    {
        "id": "stg-5",
        "tag": "Bridge",
        "enabled": True,
        "blocks": [],
        "customCue": "reflective contrasting interlude with stripped-back arrangement",
    },
    {
        "id": "stg-6",
        "tag": "Outro",
        "enabled": True,
        "blocks": [],
        "customCue": "gentle resolving cadence and gradual fade-out",
    },
)

ROLE_GAIN_DB: dict[str, float] = {
    "intro": -2.0,
    "verse": 0.0,
    "pre_chorus": 0.5,
    "chorus": 1.5,
    "bridge": -2.5,
    "outro": -2.5,
    "section": 0.0,
}

ROLE_BAR_WEIGHTS: dict[str, float] = {
    "intro": 0.75,
    "verse": 1.15,
    "pre_chorus": 0.80,
    "chorus": 1.35,
    "bridge": 0.90,
    "outro": 0.75,
    "section": 1.0,
}

_SPARSE_CUE_KEYWORDS = (
    "solo",
    "sparse",
    "without drums",
    "no drums",
    "drumless",
    "unaccompanied",
    "stripped",
    "intimate",
    "delicate",
    "whisper",
    "fade",
    "ambient pad",
)


def _slugify(text: str, max_len: int = 28) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", (text or "").lower()).strip("-")
    return slug[:max_len].strip("-") or "section"


def _parse_bpm(raw: Any) -> int:
    if raw in (None, ""):
        return DEFAULT_BPM
    try:
        val = int(round(float(raw)))
    except (TypeError, ValueError):
        return DEFAULT_BPM
    return max(40, min(240, val))


def _parse_timesignature(raw: Any) -> int:
    if raw in (None, ""):
        return DEFAULT_TIMESIGNATURE
    if isinstance(raw, (int, float)):
        val = int(round(raw))
        return val if val in (2, 3, 4, 5, 6, 7, 9, 12) else DEFAULT_TIMESIGNATURE
    text = str(raw).strip()
    if "/" in text:
        num_str, den_str = text.split("/", 1)
        try:
            num = int(num_str.strip())
            den = int(den_str.strip())
            if num == 6 and den == 8:
                return 6
            if num in (2, 3, 4, 5, 6, 7, 9, 12):
                return num
        except ValueError:
            return DEFAULT_TIMESIGNATURE
    try:
        val = int(round(float(text)))
        return val if val in (2, 3, 4, 5, 6, 7, 9, 12) else DEFAULT_TIMESIGNATURE
    except ValueError:
        return DEFAULT_TIMESIGNATURE


def _timesignature_str(timesignature: int) -> str:
    if timesignature == 6:
        return "6/8"
    return f"{timesignature}/4"


def _bar_ticks_for_timesignature(timesignature: int) -> int:
    """Return sixteenth-note ticks per bar (16 for 4/4, 12 for 3/4 or 6/8)."""
    if timesignature == 4:
        return 16
    if timesignature in (3, 6):
        return 12
    return max(4, timesignature * 4)


def _classify_stage_role(tag: str) -> str:
    norm = re.sub(r"[\s_\-]+", " ", (tag or "").lower()).strip()
    if not norm:
        return "section"
    if any(k in norm for k in ("pre chorus", "prechorus", "build up", "buildup", "pre drop", "lift")):
        return "pre_chorus"
    if any(k in norm for k in ("intro", "opening", "prelude", "overture", "prologue")):
        return "intro"
    if any(k in norm for k in ("outro", "coda", "ending", "fade", "epilogue", "resolution")):
        return "outro"
    if any(k in norm for k in ("chorus", "climax", "drop", "peak", "hook", "refrain", "finale", "anthem")):
        return "chorus"
    if any(k in norm for k in ("bridge", "interlude", "breakdown", "middle 8", "solo", "break", "turnaround")):
        return "bridge"
    if any(k in norm for k in ("verse", "theme", "exposition", "development", "stanza")):
        return "verse"
    return "section"


def _extract_global_dna(composition: dict[str, Any]) -> dict[str, Any]:
    """Extract core global style/instrumentation/mixing DNA without multi-section dynamic_arc."""
    style_raw = composition.get("style")
    if isinstance(style_raw, dict):
        style_en = str(style_raw.get("en") or style_raw.get("zh-CN") or "").strip()
    else:
        style_en = str(composition.get("styleEn") or style_raw or "").strip()

    free_prompt = str(
        composition.get("freePrompt")
        or composition.get("user_direction")
        or ""
    ).strip()

    instrumental = bool(composition.get("instrumental", True))
    vocal_raw = composition.get("vocalStyle") or composition.get("vocal_style") or ""
    if isinstance(vocal_raw, dict):
        vocal_style = str(vocal_raw.get("en") or vocal_raw.get("zh-CN") or "").strip()
    else:
        vocal_style = str(vocal_raw).strip()

    instruments: dict[str, list[str]] = {
        "lead": [],
        "harmony": [],
        "bass": [],
        "rhythm": [],
        "texture": [],
    }
    ensembles: list[str] = []
    modes: list[str] = []
    motifs: list[str] = []
    emotions: list[str] = []
    atmospheres: list[str] = []
    mixing: list[str] = []

    def _append_unique(target: list[str], value: str) -> None:
        v = value.strip()
        if v and v.lower() not in {x.lower() for x in target}:
            target.append(v)

    # Support MusicianRecipe structured fields
    recipe_inst = composition.get("instruments")
    if isinstance(recipe_inst, dict):
        for role in instruments:
            for item in recipe_inst.get(role) or []:
                _append_unique(instruments[role], str(item))

    mode_flavor = str(composition.get("mode_flavor") or "").strip()
    if mode_flavor:
        _append_unique(modes, mode_flavor)

    for src_key, dest in (
        ("motif", motifs),
        ("emotion", emotions),
        ("atmosphere", atmospheres),
    ):
        val = composition.get(src_key)
        if isinstance(val, dict):
            _append_unique(dest, str(val.get("en") or ""))
        elif isinstance(val, str):
            _append_unique(dest, val)

    for mx in composition.get("mixing_post") or []:
        _append_unique(mixing, str(mx))

    # Support ModularComposition globalBlocks (explicitly skipping kind == "arc")
    for blk in composition.get("globalBlocks") or []:
        if not isinstance(blk, dict) or not blk.get("enabled", True):
            continue
        kind = str(blk.get("kind") or "").strip().lower()
        val = str(blk.get("value") or "").strip()
        label_en = str(blk.get("labelEn") or val).strip()
        if not val:
            continue
        if kind == "arc":
            # Intentionally excluded: replaced by per-stage role/cue caption
            continue
        if kind == "ensemble":
            _append_unique(ensembles, label_en or val)
        elif kind == "instrument":
            role = str(blk.get("role") or "lead").strip().lower()
            if role not in instruments:
                role = "lead"
            _append_unique(instruments[role], val)
        elif kind == "mode":
            _append_unique(modes, label_en or val)
        elif kind == "motif":
            _append_unique(motifs, val)
        elif kind == "emotion":
            _append_unique(emotions, val)
        elif kind == "atmosphere":
            _append_unique(atmospheres, val)
        elif kind == "mixing":
            _append_unique(mixing, val)

    if not style_en and ensembles:
        style_en = " + ".join(ensembles) + " arrangement"
    if not style_en and free_prompt:
        style_en = free_prompt
        free_prompt = ""
    if not style_en:
        style_en = "Modern studio instrumental arrangement" if instrumental else "Modern studio song arrangement"

    return {
        "style_en": style_en,
        "free_prompt": free_prompt,
        "instrumental": instrumental,
        "vocal_style": vocal_style,
        "instruments": instruments,
        "ensembles": ensembles,
        "modes": modes,
        "motifs": motifs,
        "emotions": emotions,
        "atmospheres": atmospheres,
        "mixing": mixing,
    }


def _extract_stage_local_details(stage: dict[str, Any]) -> tuple[list[str], str, str]:
    """Return (local_block_values, custom_cue, merged_cue) for a single stage."""
    local_vals: list[str] = []
    seen: set[str] = set()
    for blk in stage.get("blocks") or []:
        if not isinstance(blk, dict) or not blk.get("enabled", True):
            continue
        val = _sanitize_bracket_text(str(blk.get("labelEn") or blk.get("value") or ""))
        if not val:
            val = _sanitize_bracket_text(str(blk.get("value") or ""))
        if val and val.lower() not in seen:
            seen.add(val.lower())
            local_vals.append(val)
    custom_cue = _sanitize_bracket_text(str(stage.get("customCue") or stage.get("cue") or ""))
    parts = list(local_vals)
    if custom_cue and custom_cue.lower() not in seen:
        parts.append(custom_cue)
    return local_vals, custom_cue, ", ".join(parts)


def _build_section_caption(
    dna: dict[str, Any],
    *,
    tag: str,
    role: str,
    local_vals: list[str],
    custom_cue: str,
    merged_cue: str,
) -> str:
    """Build a dedicated, non-contradictory caption tailored to one musical stage."""
    parts: list[str] = [dna["style_en"]]
    if dna["modes"]:
        parts.append(f"in {', '.join(dna['modes'])}")
    if dna["free_prompt"]:
        parts.append(dna["free_prompt"])

    cue_lower = merged_cue.lower()
    is_explicit_sparse = any(kw in cue_lower for kw in _SPARSE_CUE_KEYWORDS)
    inst = dna["instruments"]
    lead_list = inst["lead"]
    harmony_list = inst["harmony"]
    bass_list = inst["bass"]
    rhythm_list = inst["rhythm"]
    texture_list = inst["texture"]

    # Stage-specific directive & non-contradictory instrumentation subset
    if role == "intro":
        focus = merged_cue or (", ".join(lead_list[:2] + texture_list[:1]) or "sparse melodic motif")
        if is_explicit_sparse or not rhythm_list:
            parts.append(
                f"{tag} section: sparse, intimate opening focusing on {focus}, "
                "no drums or heavy percussion, airy spacious introduction"
            )
        else:
            parts.append(
                f"{tag} section: restrained, atmospheric opening introducing {focus}, "
                "light minimalist backing without full drum kit or climax percussion"
            )
    elif role == "outro":
        focus = merged_cue or (", ".join(lead_list[:2] + texture_list[:1]) or "soft melodic echo")
        parts.append(
            f"{tag} section: gentle resolving fade-out focusing on {focus}, "
            "thinning arrangement, settling calmly to a peaceful ending without heavy percussion"
        )
    elif role == "bridge":
        focus = merged_cue or (", ".join(lead_list[:2] + harmony_list[:1]) or "expressive melodic contrast")
        parts.append(
            f"{tag} section: stripped-back contrasting interlude spotlighting {focus}, "
            "open breathing room and tender dynamic pullback"
        )
    elif role == "pre_chorus":
        focus = merged_cue or "rising harmonic motion"
        inst_bits: list[str] = []
        if lead_list:
            inst_bits.append(f"led by {', '.join(lead_list)}")
        if harmony_list:
            inst_bits.append(f"supported by {', '.join(harmony_list)}")
        if rhythm_list and not is_explicit_sparse:
            inst_bits.append(f"building pulse with {', '.join(rhythm_list)}")
        inst_clause = f" ({', '.join(inst_bits)})" if inst_bits else ""
        parts.append(
            f"{tag} section: rising anticipation and forward momentum featuring {focus}{inst_clause}, "
            "tightening rhythmic lift toward the peak"
        )
    elif role == "chorus":
        focus = merged_cue or "soaring peak hook"
        inst_bits = []
        if lead_list:
            inst_bits.append(f"led by {', '.join(lead_list)}")
        if harmony_list:
            inst_bits.append(f"layered with {', '.join(harmony_list)}")
        if bass_list:
            inst_bits.append(f"anchored by {', '.join(bass_list)}")
        if rhythm_list and not is_explicit_sparse:
            inst_bits.append(f"driven by {', '.join(rhythm_list)}")
        if texture_list:
            inst_bits.append(f"textured with {', '.join(texture_list)}")
        inst_clause = f", {', '.join(inst_bits)}" if inst_bits else ""
        parts.append(
            f"{tag} section: full ensemble peak energy and rich dynamic impact featuring {focus}{inst_clause}"
        )
    elif role == "verse":
        focus = merged_cue or "steady narrative groove"
        inst_bits = []
        if lead_list:
            inst_bits.append(f"led by {', '.join(lead_list)}")
        if harmony_list:
            inst_bits.append(f"with {', '.join(harmony_list)}")
        if bass_list:
            inst_bits.append(f"grounded by {', '.join(bass_list)}")
        if rhythm_list and not is_explicit_sparse:
            inst_bits.append(f"steady groove from {', '.join(rhythm_list)}")
        inst_clause = f", {', '.join(inst_bits)}" if inst_bits else ""
        parts.append(
            f"{tag} section: balanced mid-energy groove featuring {focus}{inst_clause}, "
            "controlled headroom leaving space for higher sections"
        )
    else:
        focus = merged_cue or "focused thematic development"
        inst_bits = []
        if lead_list:
            inst_bits.append(f"led by {', '.join(lead_list)}")
        if harmony_list:
            inst_bits.append(f"layered with {', '.join(harmony_list)}")
        if rhythm_list and not is_explicit_sparse:
            inst_bits.append(f"with {', '.join(rhythm_list)}")
        inst_clause = f", {', '.join(inst_bits)}" if inst_bits else ""
        parts.append(f"{tag} section: dedicated arrangement featuring {focus}{inst_clause}")

    if dna["motifs"]:
        parts.append(f"built around a {', '.join(dna['motifs'])}")
    if dna["emotions"]:
        parts.append(f"{', '.join(dna['emotions'])} mood")
    if dna["atmospheres"]:
        parts.append(f"evoking {', '.join(dna['atmospheres'])}")
    if dna["mixing"]:
        parts.append(f"production featuring {', '.join(dna['mixing'])}")
    if not dna["instrumental"] and dna["vocal_style"]:
        parts.append(f"featuring {dna['vocal_style']}")
    elif dna["instrumental"]:
        parts.append("instrumental, no vocals")

    # Clean punctuation join
    cleaned = [p.strip().rstrip(". ") for p in parts if p and p.strip()]
    return ". ".join(cleaned) + "."


def _allocate_stage_bars(
    stages: list[dict[str, Any]],
    roles: list[str],
    total_bars: int,
) -> list[int]:
    """Allocate `total_bars` across stages with every stage >= 2 bars."""
    n = len(stages)
    if n == 0:
        return []
    min_bars = 2
    effective_total = max(total_bars, n * min_bars)

    weights: list[float] = []
    for stg, role in zip(stages, roles):
        explicit = stg.get("bars")
        if explicit not in (None, ""):
            try:
                w = max(0.5, float(explicit))
            except (TypeError, ValueError):
                w = ROLE_BAR_WEIGHTS.get(role, 1.0)
        else:
            w = ROLE_BAR_WEIGHTS.get(role, 1.0)
        weights.append(w)

    counts = [min_bars] * n
    remaining = effective_total - n * min_bars
    if remaining <= 0:
        return counts

    weight_sum = sum(weights) or float(n)
    raw_extras = [remaining * (w / weight_sum) for w in weights]
    floor_extras = [int(math.floor(x)) for x in raw_extras]
    for i, ext in enumerate(floor_extras):
        counts[i] += ext

    leftover = remaining - sum(floor_extras)
    if leftover > 0:
        # Largest-remainder distribution
        order = sorted(
            range(n),
            key=lambda idx: (raw_extras[idx] - floor_extras[idx], weights[idx]),
            reverse=True,
        )
        for idx in order[:leftover]:
            counts[idx] += 1

    return counts


def plan_segmented_stages(
    composition: dict[str, Any],
    *,
    pad_seconds: float = 2.0,
    crossfade_seconds: float = 0.65,
) -> list[dict[str, Any]]:
    """Plan per-stage bar allocations, timings, dynamic arc gains, and non-contradictory captions."""
    comp = composition if isinstance(composition, dict) else {}

    raw_stages = comp.get("stages") or comp.get("sections") or []
    enabled_stages = [
        dict(s) for s in raw_stages
        if isinstance(s, dict) and s.get("enabled", True)
    ]
    if not enabled_stages:
        enabled_stages = [dict(s) for s in DEFAULT_SIX_STAGES]

    bpm = _parse_bpm(comp.get("bpm"))
    keyscale = str(comp.get("keyscale") or "").strip() or DEFAULT_KEYSCALE
    timesignature = _parse_timesignature(comp.get("timesignature"))

    dur_raw = comp.get("duration")
    try:
        duration = float(dur_raw) if dur_raw not in (None, "", 0) else DEFAULT_DURATION_SECONDS
    except (TypeError, ValueError):
        duration = DEFAULT_DURATION_SECONDS
    duration = max(12.0, min(600.0, duration))

    bar_ticks = _bar_ticks_for_timesignature(timesignature)
    sec_per_bar = (bar_ticks / 4.0) * (60.0 / float(bpm))
    total_bars = max(len(enabled_stages) * 2, int(round(duration / sec_per_bar)))

    roles = [_classify_stage_role(str(s.get("tag") or f"Section {i + 1}")) for i, s in enumerate(enabled_stages)]
    bar_counts = _allocate_stage_bars(enabled_stages, roles, total_bars)
    dna = _extract_global_dna(comp)

    effective_pad = max(float(pad_seconds), float(crossfade_seconds))
    plans: list[dict[str, Any]] = []
    bar_cursor = 1
    time_cursor = 0.0

    for idx, (stg, role, bar_count) in enumerate(zip(enabled_stages, roles, bar_counts)):
        tag = _sanitize_bracket_text(str(stg.get("tag") or "")) or f"Section {idx + 1}"
        stg_id = str(stg.get("id") or f"stg-{idx + 1}").strip()
        local_vals, custom_cue, merged_cue = _extract_stage_local_details(stg)
        target_seconds = round(bar_count * sec_per_bar, 4)
        render_duration = max(12.0, round(target_seconds + effective_pad, 2))
        target_gain_db = ROLE_GAIN_DB.get(role, 0.0)
        section_caption = _build_section_caption(
            dna,
            tag=tag,
            role=role,
            local_vals=local_vals,
            custom_cue=custom_cue,
            merged_cue=merged_cue,
        )

        plans.append({
            "index": idx,
            "id": stg_id,
            "tag": tag,
            "role": role,
            "cue": merged_cue,
            "lyrics": str(stg.get("lyrics") or ""),
            "start_bar": bar_cursor,
            "end_bar": bar_cursor + bar_count - 1,
            "bar_count": bar_count,
            "sec_per_bar": round(sec_per_bar, 6),
            "start_seconds": round(time_cursor, 4),
            "target_seconds": target_seconds,
            "render_duration": render_duration,
            "crossfade_seconds": float(crossfade_seconds),
            "target_gain_db": target_gain_db,
            "bpm": bpm,
            "keyscale": keyscale,
            "timesignature": timesignature,
            "section_caption": section_caption,
            "plan_caption": section_caption,
            "plan_caption_prompt": True,
            "abc_slice": None,
        })
        bar_cursor += bar_count
        time_cursor += bar_count * sec_per_bar

    return plans


def _is_section_comment(line: str) -> bool:
    stripped = line.lstrip()
    return stripped.startswith("%") and not stripped.startswith("%%")


def _is_voice_or_directive(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return True
    if stripped.startswith("%"):
        return True
    if re.match(r"^[A-Za-z]:", stripped):
        return True
    return False


def _ensure_closing_barline(line: str) -> str:
    """Ensure a music bar line ends cleanly with `|]`."""
    trimmed = line.rstrip()
    if not trimmed:
        return trimmed
    if trimmed.endswith("|]"):
        return trimmed
    if trimmed.endswith("||"):
        return trimmed[:-2] + "|]"
    if trimmed.endswith("|"):
        return trimmed[:-1] + "|]"
    return trimmed + " |]"


def slice_abc_for_section(full_abc: str, section_index: int) -> str | None:
    """Extract ABC header (X:..K:) + only the `section_index`-th `% <section>` block ending with `|]`."""
    if not full_abc or not isinstance(full_abc, str) or section_index < 0:
        return None

    lines = full_abc.replace("\r\n", "\n").replace("\r", "\n").splitlines()
    k_idx: int | None = None
    for idx, line in enumerate(lines):
        if re.match(r"^\s*K\s*:", line):
            k_idx = idx
            break
    if k_idx is None:
        return None

    header_lines = [ln.rstrip() for ln in lines[: k_idx + 1] if ln.strip()]
    body_lines = lines[k_idx + 1 :]

    # Preserve any voice definitions / directives appearing right after K: before the first % section
    preamble_lines: list[str] = []
    sections: list[list[str]] = []
    current_section: list[str] | None = None
    current_has_music = False

    for raw_line in body_lines:
        stripped = raw_line.strip()
        if not stripped:
            continue
        if _is_section_comment(stripped):
            if current_section is None or current_has_music:
                if current_section is not None:
                    sections.append(current_section)
                current_section = [raw_line.rstrip()]
                current_has_music = False
            else:
                current_section.append(raw_line.rstrip())
            continue

        if current_section is None:
            if re.match(r"^(V:|%%)", stripped):
                preamble_lines.append(raw_line.rstrip())
            else:
                # Score has music bars without explicit `% <section>` markers
                current_section = [raw_line.rstrip()]
                current_has_music = True
        else:
            current_section.append(raw_line.rstrip())
            if not _is_voice_or_directive(stripped):
                current_has_music = True

    if current_section is not None:
        sections.append(current_section)

    if section_index >= len(sections):
        return None

    chosen = list(sections[section_index])
    if not any(not _is_voice_or_directive(ln) for ln in chosen):
        return None

    # Track final music line index per voice across BOTH standalone `V: <id>` and inline `[V: <id>]`
    # lines so mid-section voice interleaving never prematurely closes a voice with `|]`.
    last_music_idx_by_voice: dict[str, int] = {}
    current_voice = "_default"
    for i, ln in enumerate(chosen):
        stripped = ln.strip()
        if not stripped or stripped.startswith("%"):
            continue
        standalone_v = re.match(r"^V\s*:\s*(.*)$", stripped)
        if standalone_v:
            parts = standalone_v.group(1).strip().split()
            current_voice = parts[0] if parts else "_default"
            continue
        inline_v = re.match(r"^\[V\s*:\s*([^\]]+)\]\s*(.*)$", stripped)
        if inline_v:
            parts = inline_v.group(1).strip().split()
            current_voice = parts[0] if parts else "_default"
            rest = inline_v.group(2).strip()
            if rest and not rest.startswith("%"):
                last_music_idx_by_voice[current_voice] = i
            continue
        if not _is_voice_or_directive(stripped):
            last_music_idx_by_voice[current_voice] = i

    for music_idx in sorted(set(last_music_idx_by_voice.values())):
        chosen[music_idx] = _ensure_closing_barline(chosen[music_idx])

    output_lines = header_lines + preamble_lines + chosen
    return "\n".join(output_lines).strip()


def _resample_stereo_f32(
    samples: array.array,
    src_sr: int,
    dst_sr: int,
) -> array.array:
    """Linear-interpolation resampler for interleaved stereo float32 samples."""
    if src_sr == dst_sr or len(samples) < 4:
        return samples
    src_frames = len(samples) // 2
    dst_frames = max(1, int(round(src_frames * (dst_sr / float(src_sr)))))
    out = array.array("f", [0.0]) * (dst_frames * 2)
    ratio = src_sr / float(dst_sr)
    max_src = src_frames - 1
    for i in range(dst_frames):
        pos = i * ratio
        idx = int(pos)
        frac = pos - idx
        if idx >= max_src:
            b = max_src * 2
            out[i * 2] = samples[b]
            out[i * 2 + 1] = samples[b + 1]
        else:
            b0 = idx * 2
            b1 = b0 + 2
            inv = 1.0 - frac
            out[i * 2] = samples[b0] * inv + samples[b1] * frac
            out[i * 2 + 1] = samples[b0 + 1] * inv + samples[b1 + 1] * frac
    return out


def _decode_wav_stdlib_stereo_f32(audio_path: Path, sample_rate: int) -> array.array | None:
    """Pure-stdlib wave decoder returning interleaved stereo float32 PCM at `sample_rate`."""
    try:
        with wave.open(str(audio_path), "rb") as wf:
            ch = wf.getnchannels()
            sw = wf.getsampwidth()
            sr = wf.getframerate()
            n_frames = wf.getnframes()
            raw = wf.readframes(n_frames)
    except Exception:
        return None

    if ch < 1 or n_frames <= 0:
        return None

    out = array.array("f")
    if sw == 2:
        usable = len(raw) - (len(raw) % (2 * ch))
        ints = array.array("h")
        ints.frombytes(raw[:usable])
        if sys.byteorder != "little":
            ints.byteswap()
        scale = 1.0 / 32768.0
        frames = len(ints) // ch
        out = array.array("f", [0.0]) * (frames * 2)
        if ch == 2:
            for i in range(frames * 2):
                out[i] = ints[i] * scale
        elif ch == 1:
            for i in range(frames):
                v = ints[i] * scale
                out[i * 2] = v
                out[i * 2 + 1] = v
        else:
            for i in range(frames):
                base = i * ch
                out[i * 2] = ints[base] * scale
                out[i * 2 + 1] = ints[base + 1] * scale
    elif sw == 1:
        frames = len(raw) // ch
        out = array.array("f", [0.0]) * (frames * 2)
        for i in range(frames):
            base = i * ch
            l_val = (raw[base] - 128) / 128.0
            r_val = (raw[base + 1] - 128) / 128.0 if ch > 1 else l_val
            out[i * 2] = l_val
            out[i * 2 + 1] = r_val
    elif sw == 3:
        stride = 3 * ch
        frames = len(raw) // stride
        out = array.array("f", [0.0]) * (frames * 2)
        scale = 1.0 / 8388608.0
        for i in range(frames):
            base = i * stride
            b0 = raw[base : base + 3]
            l_int = int.from_bytes(b0, "little", signed=True)
            if ch > 1:
                b1 = raw[base + 3 : base + 6]
                r_int = int.from_bytes(b1, "little", signed=True)
            else:
                r_int = l_int
            out[i * 2] = l_int * scale
            out[i * 2 + 1] = r_int * scale
    elif sw == 4:
        usable = len(raw) - (len(raw) % (4 * ch))
        ints32 = array.array("i")
        ints32.frombytes(raw[:usable])
        if sys.byteorder != "little":
            ints32.byteswap()
        scale = 1.0 / 2147483648.0
        frames = len(ints32) // ch
        out = array.array("f", [0.0]) * (frames * 2)
        for i in range(frames):
            base = i * ch
            l_val = ints32[base] * scale
            r_val = ints32[base + 1] * scale if ch > 1 else l_val
            out[i * 2] = l_val
            out[i * 2 + 1] = r_val
    else:
        return None

    if sr != sample_rate:
        out = _resample_stereo_f32(out, sr, sample_rate)
    return out


def _decode_audio_stereo_f32(audio_path: Path, sample_rate: int = 44100) -> array.array:
    """Decode audio file via ffmpeg to stereo float32 PCM, with stdlib wave fallback for .wav."""
    path = Path(audio_path)
    if not path.is_file() or path.stat().st_size < 44:
        raise RuntimeError(f"Segment audio file missing or empty: {path}")

    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        try:
            proc = subprocess.run(
                [
                    ffmpeg,
                    "-v",
                    "error",
                    "-i",
                    str(path),
                    "-f",
                    "f32le",
                    "-acodec",
                    "pcm_f32le",
                    "-ac",
                    "2",
                    "-ar",
                    str(sample_rate),
                    "pipe:1",
                ],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=60,
                **windows_no_window_kwargs(force=True),
            )
            if proc.returncode == 0 and len(proc.stdout) >= 8:
                usable = len(proc.stdout) - (len(proc.stdout) % 8)
                arr = array.array("f")
                arr.frombytes(proc.stdout[:usable])
                if sys.byteorder != "little":
                    arr.byteswap()
                return arr
        except Exception:
            pass

    if path.suffix.lower() == ".wav":
        decoded = _decode_wav_stdlib_stereo_f32(path, sample_rate)
        if decoded is not None and len(decoded) >= 2:
            return decoded

    raise RuntimeError(f"Failed to decode audio segment (ffmpeg/wave unavailable): {path}")


def _encode_audio_stereo_f32(
    samples: array.array,
    output_path: Path,
    *,
    sample_rate: int = 44100,
    audio_format: str = "mp3",
) -> Path:
    """Encode stereo float32 PCM samples to mp3/flac/wav/ogg (ffmpeg with wave fallback for .wav)."""
    dest = Path(output_path).expanduser().resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    fmt = (audio_format or dest.suffix.lstrip(".") or "mp3").lower()
    if fmt not in SUPPORTED_AUDIO_FORMATS:
        raise ValueError(f"Unsupported audio format '{fmt}'. Choose {', '.join(SUPPORTED_AUDIO_FORMATS)}.")
    if dest.suffix.lower().lstrip(".") != fmt:
        dest = dest.with_suffix(f".{fmt}")

    # Convert stereo float32 to clamped int16 PCM
    n_samples = len(samples)
    pcm_i16 = array.array("h", [0]) * n_samples
    for i in range(n_samples):
        val = samples[i]
        if not math.isfinite(val):
            val = 0.0
        elif val > 1.0:
            val = 1.0
        elif val < -1.0:
            val = -1.0
        pcm_i16[i] = int(round(val * 32767.0))
    if sys.byteorder != "little":
        pcm_i16.byteswap()

    ffmpeg = shutil.which("ffmpeg")
    if fmt == "wav" or not ffmpeg:
        if fmt != "wav":
            raise RuntimeError(f"ffmpeg is required to encode '{fmt}' output: {dest}")
        with tempfile.NamedTemporaryFile(dir=dest.parent, suffix=".tmp.wav", delete=False) as tf:
            tmp_wav = Path(tf.name)
        try:
            with wave.open(str(tmp_wav), "wb") as wf:
                wf.setnchannels(2)
                wf.setsampwidth(2)
                wf.setframerate(sample_rate)
                wf.writeframes(pcm_i16.tobytes())
            tmp_wav.replace(dest)
        finally:
            if tmp_wav.exists():
                tmp_wav.unlink(missing_ok=True)
        return dest

    with tempfile.TemporaryDirectory(prefix="tape-deck-seg-") as tmpdir:
        tmp_wav = Path(tmpdir) / "stitched.wav"
        with wave.open(str(tmp_wav), "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(pcm_i16.tobytes())

        tmp_out = Path(tmpdir) / f"stitched.{fmt}"
        cmd = [ffmpeg, "-y", "-v", "error", "-i", str(tmp_wav)]
        if fmt == "mp3":
            cmd.extend(["-codec:a", "libmp3lame", "-b:a", "256k"])
        elif fmt == "flac":
            cmd.extend(["-codec:a", "flac"])
        elif fmt == "ogg":
            cmd.extend(["-codec:a", "libvorbis", "-q:a", "6"])
        cmd.append(str(tmp_out))

        proc = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=120,
            **windows_no_window_kwargs(force=True),
        )
        if proc.returncode != 0 or not tmp_out.is_file():
            err = (proc.stderr or b"").decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"ffmpeg failed to encode {fmt}: {err}")
        shutil.move(str(tmp_out), str(dest))
    return dest


def _compute_rms_and_peak(samples: array.array, start_frame: int = 0, end_frame: int | None = None) -> tuple[float, float]:
    """Return (rms_linear, peak_linear) for stereo interleaved float32 samples."""
    total_frames = len(samples) // 2
    s_f = max(0, min(start_frame, total_frames))
    e_f = total_frames if end_frame is None else max(s_f, min(end_frame, total_frames))
    n_samples = (e_f - s_f) * 2
    if n_samples <= 0:
        return 0.0, 0.0

    sq_sum = 0.0
    peak = 0.0
    start_idx = s_f * 2
    end_idx = e_f * 2
    for i in range(start_idx, end_idx):
        v = samples[i]
        if not math.isfinite(v):
            continue
        av = abs(v)
        if av > peak:
            peak = av
        sq_sum += v * v
    return math.sqrt(sq_sum / float(n_samples)), peak


def _radix2_fft(buf: list[complex]) -> list[complex]:
    """Iterative in-place Cooley-Tukey radix-2 FFT (length must be power of 2)."""
    n = len(buf)
    if n <= 1:
        return buf
    # Bit-reversal permutation
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j ^= bit
        if i < j:
            buf[i], buf[j] = buf[j], buf[i]

    size = 2
    while size <= n:
        half = size >> 1
        angle = -2.0 * math.pi / size
        w_step = complex(math.cos(angle), math.sin(angle))
        for start in range(0, n, size):
            w = 1.0 + 0.0j
            for k in range(half):
                u = buf[start + k]
                t = w * buf[start + k + half]
                buf[start + k] = u + t
                buf[start + k + half] = u - t
                w *= w_step
        size <<= 1
    return buf


def _mean_magnitude_spectrum(
    samples: array.array,
    start_frame: int,
    end_frame: int,
    *,
    fft_size: int = 512,
    max_frames: int = 12,
) -> list[float]:
    """Compute mean positive-frequency magnitude spectrum (excluding DC) over a stereo window."""
    total_frames = len(samples) // 2
    s_f = max(0, min(start_frame, total_frames))
    e_f = max(s_f, min(end_frame, total_frames))
    win_len = e_f - s_f
    if win_len < 16:
        return [0.0] * (fft_size // 2)

    # Choose largest power-of-2 <= min(fft_size, win_len)
    eff_fft = fft_size
    while eff_fft > win_len and eff_fft > 32:
        eff_fft >>= 1
    n_bins = eff_fft // 2

    # Fast numpy path when installed
    try:
        import numpy as np  # type: ignore

        raw_slice = np.frombuffer(samples, dtype=np.float32)[s_f * 2 : e_f * 2].reshape(-1, 2)
        mono = 0.5 * (raw_slice[:, 0] + raw_slice[:, 1])
        if len(mono) < eff_fft:
            mono = np.pad(mono, (0, eff_fft - len(mono)))
        hop = max(1, (len(mono) - eff_fft) // max(1, max_frames - 1)) if len(mono) > eff_fft else eff_fft
        starts = list(range(0, len(mono) - eff_fft + 1, hop))[:max_frames]
        if not starts:
            starts = [0]
        hann = np.hanning(eff_fft).astype(np.float32)
        acc = np.zeros(n_bins, dtype=np.float64)
        for st in starts:
            seg = mono[st : st + eff_fft] * hann
            mag = np.abs(np.fft.rfft(seg))
            acc += mag[1 : n_bins + 1]
        acc /= float(len(starts))
        return [float(x) for x in acc]
    except Exception:
        pass

    hann = [0.5 * (1.0 - math.cos(2.0 * math.pi * k / (eff_fft - 1))) for k in range(eff_fft)]
    if win_len <= eff_fft:
        starts = [s_f]
    else:
        span = win_len - eff_fft
        count = min(max_frames, max(1, win_len // (eff_fft // 2)))
        if count == 1:
            starts = [s_f]
        else:
            starts = [s_f + int(round(i * span / float(count - 1))) for i in range(count)]

    acc = [0.0] * n_bins
    for st in starts:
        buf = [0.0j] * eff_fft
        avail = min(eff_fft, e_f - st)
        for k in range(avail):
            idx = (st + k) * 2
            mono_val = 0.5 * (samples[idx] + samples[idx + 1])
            buf[k] = complex(mono_val * hann[k], 0.0)
        spec = _radix2_fft(buf)
        for b in range(n_bins):
            acc[b] += abs(spec[b + 1])

    inv_n = 1.0 / float(len(starts))
    return [x * inv_n for x in acc]


def _spectral_cosine_distance(spec_a: list[float], spec_b: list[float]) -> float:
    """Normalized cosine distance in [0.0, 1.0] between two non-negative magnitude spectra."""
    n = min(len(spec_a), len(spec_b))
    if n == 0:
        return 0.0
    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for i in range(n):
        a = spec_a[i]
        b = spec_b[i]
        dot += a * b
        norm_a += a * a
        norm_b += b * b
    if norm_a < 1e-12 and norm_b < 1e-12:
        return 0.0
    if norm_a < 1e-12 or norm_b < 1e-12:
        return 1.0
    cos_sim = dot / math.sqrt(norm_a * norm_b)
    cos_sim = max(0.0, min(1.0, cos_sim))
    return 1.0 - cos_sim


def _compute_seam_metrics(
    samples: array.array,
    seam_start_frame: int,
    *,
    sample_rate: int,
    seam_index: int,
    from_stage: str,
    to_stage: str,
    actual_crossfade_frames: int,
) -> dict[str, Any]:
    """Measure objective loudness jump, spectral jump, and smoothness score across a seam."""
    total_frames = len(samples) // 2
    seam_end_frame = min(total_frames, seam_start_frame + max(0, actual_crossfade_frames))
    win_frames = min(sample_rate, seam_start_frame, total_frames - seam_end_frame)
    if win_frames < 32:
        # Fallback to midpoint flanking if segment after crossfade is very short
        mid = min(total_frames, seam_start_frame + (actual_crossfade_frames // 2))
        win_frames = min(sample_rate, mid, total_frames - mid)
        if win_frames < 32:
            return {
                "seam_index": seam_index,
                "from_stage": from_stage,
                "to_stage": to_stage,
                "seam_time_seconds": round(seam_start_frame / float(sample_rate), 4),
                "crossfade_seconds": round(actual_crossfade_frames / float(sample_rate), 4),
                "loudness_jump_db": 0.0,
                "spectral_jump": 0.0,
                "seam_smoothness_score": 100.0,
            }
        before_start, before_end = mid - win_frames, mid
        after_start, after_end = mid, mid + win_frames
    else:
        before_start, before_end = seam_start_frame - win_frames, seam_start_frame
        after_start, after_end = seam_end_frame, seam_end_frame + win_frames

    rms_before, _ = _compute_rms_and_peak(samples, before_start, before_end)
    rms_after, _ = _compute_rms_and_peak(samples, after_start, after_end)
    db_before = 20.0 * math.log10(max(rms_before, 1e-6))
    db_after = 20.0 * math.log10(max(rms_after, 1e-6))
    loudness_jump_db = abs(db_after - db_before)

    spec_before = _mean_magnitude_spectrum(samples, before_start, before_end)
    spec_after = _mean_magnitude_spectrum(samples, after_start, after_end)
    spectral_jump = _spectral_cosine_distance(spec_before, spec_after)

    # Transparent composite score (0..100) penalizing loudness and spectral discontinuities
    loudness_penalty = min(50.0, loudness_jump_db * 6.5)
    spectral_penalty = min(60.0, spectral_jump * 70.0)
    smoothness = max(0.0, min(100.0, 100.0 - loudness_penalty - spectral_penalty))

    return {
        "seam_index": seam_index,
        "from_stage": from_stage,
        "to_stage": to_stage,
        "seam_time_seconds": round(seam_start_frame / float(sample_rate), 4),
        "crossfade_seconds": round(actual_crossfade_frames / float(sample_rate), 4),
        "loudness_jump_db": round(loudness_jump_db, 3),
        "spectral_jump": round(spectral_jump, 4),
        "seam_smoothness_score": round(smoothness, 2),
    }


def _apply_soft_limiter(samples: array.array) -> float:
    """Apply smooth C1 tanh soft-clipping above SOFT_CLIP_THRESHOLD and return final peak."""
    peak = 0.0
    n = len(samples)
    for i in range(n):
        v = samples[i]
        if not math.isfinite(v):
            samples[i] = 0.0
            continue
        av = abs(v)
        if av > peak:
            peak = av

    if peak <= SOFT_CLIP_THRESHOLD:
        return peak

    headroom = SOFT_CLIP_CEILING - SOFT_CLIP_THRESHOLD
    new_peak = 0.0
    for i in range(n):
        v = samples[i]
        av = abs(v)
        if av > SOFT_CLIP_THRESHOLD:
            limited = SOFT_CLIP_THRESHOLD + headroom * math.tanh((av - SOFT_CLIP_THRESHOLD) / headroom)
            v = limited if v >= 0.0 else -limited
            samples[i] = v
            av = limited
        if av > new_peak:
            new_peak = av
    return new_peak


def stitch_audio_segments(
    segment_paths: list[Path],
    stage_plans: list[dict[str, Any]],
    output_path: Path,
    *,
    crossfade_seconds: float = 0.65,
    sample_rate: int = 44100,
    audio_format: str = "mp3",
) -> dict[str, Any]:
    """Decode, level, beat-align, equal-power crossfade stitch, limit, measure, and encode segments."""
    if not segment_paths:
        raise ValueError("segment_paths must contain at least one audio file.")
    if len(segment_paths) != len(stage_plans):
        raise ValueError(
            f"segment_paths ({len(segment_paths)}) and stage_plans ({len(stage_plans)}) must have the same length."
        )

    n_segs = len(segment_paths)
    xfade_frames_req = max(0, int(round(max(0.0, float(crossfade_seconds)) * sample_rate)))

    # 1. Decode and trim each segment to exact target_seconds (+ overlap tail on non-final segments)
    trimmed_segments: list[array.array] = []
    target_frames_list: list[int] = []
    applied_gains_db: list[float] = []
    prev_target_arc_db: float | None = None

    for idx, (seg_path, plan) in enumerate(zip(segment_paths, stage_plans)):
        raw = _decode_audio_stereo_f32(Path(seg_path), sample_rate=sample_rate)
        avail_frames = len(raw) // 2
        if avail_frames < 1:
            raise RuntimeError(f"Decoded segment {idx} has zero frames: {seg_path}")

        target_sec = float(plan.get("target_seconds") or (avail_frames / float(sample_rate)))
        target_frames = max(1, int(round(target_sec * sample_rate)))
        is_last = idx == (n_segs - 1)
        desired_frames = target_frames if is_last else (target_frames + xfade_frames_req)

        if avail_frames >= desired_frames:
            seg = array.array("f", raw[: desired_frames * 2])
        else:
            # Keep all available audio without injecting silence at a seam
            seg = array.array("f", raw[: avail_frames * 2])
            if avail_frames < target_frames:
                target_frames = avail_frames

        # Gentle RMS loudness leveling toward -16 dBFS + stage dynamic arc (clamped <= 4 dB swing & no clip)
        raw_arc_db = float(plan.get("target_gain_db", 0.0))
        if prev_target_arc_db is not None:
            arc_db = max(
                prev_target_arc_db - MAX_GAIN_SWING_DB,
                min(prev_target_arc_db + MAX_GAIN_SWING_DB, raw_arc_db),
            )
        else:
            arc_db = raw_arc_db
        prev_target_arc_db = arc_db

        seg_rms, seg_peak = _compute_rms_and_peak(seg, 0, min(target_frames, len(seg) // 2))
        if seg_rms > 1e-5:
            measured_db = 20.0 * math.log10(seg_rms)
            desired_db = BASE_LOUDNESS_DBFS + arc_db
            gain_db = max(-MAX_GAIN_SWING_DB, min(MAX_GAIN_SWING_DB, desired_db - measured_db))
            # Prevent individual segment clipping prior to crossfade
            if seg_peak > 1e-6:
                max_safe_db = 20.0 * math.log10(SOFT_CLIP_THRESHOLD / seg_peak)
                if gain_db > max_safe_db:
                    gain_db = max(-MAX_GAIN_SWING_DB, min(gain_db, max_safe_db))
        else:
            gain_db = 0.0

        gain_lin = 10.0 ** (gain_db / 20.0)
        if abs(gain_lin - 1.0) > 1e-5:
            for i in range(len(seg)):
                seg[i] *= gain_lin

        applied_gains_db.append(round(gain_db, 3))
        trimmed_segments.append(seg)
        target_frames_list.append(target_frames)

    # 2. Gentle edge fades: fade-in on segment 0, fade-out on final segment
    first_seg = trimmed_segments[0]
    first_frames = len(first_seg) // 2
    fade_in_frames = min(int(round(0.03 * sample_rate)), max(1, first_frames // 20))
    if fade_in_frames > 1:
        denom = float(fade_in_frames - 1)
        for f in range(fade_in_frames):
            w = math.sin(0.5 * math.pi * (f / denom))
            first_seg[f * 2] *= w
            first_seg[f * 2 + 1] *= w

    last_seg = trimmed_segments[-1]
    last_frames = len(last_seg) // 2
    fade_out_frames = min(int(round(0.35 * sample_rate)), max(1, last_frames // 8))
    if fade_out_frames > 1:
        denom = float(fade_out_frames - 1)
        start_fo = last_frames - fade_out_frames
        for f in range(fade_out_frames):
            w = math.cos(0.5 * math.pi * (f / denom))
            idx = (start_fo + f) * 2
            last_seg[idx] *= w
            last_seg[idx + 1] *= w

    # 3. Beat-aligned equal-power (cos/sin) crossfade assembly
    stitched = array.array("f", trimmed_segments[0])
    cursor_frame = target_frames_list[0]
    seam_records: list[tuple[int, int, int]] = []  # (seam_index, seam_center_frame, actual_xfade)

    for idx in range(1, n_segs):
        curr = trimmed_segments[idx]
        curr_frames = len(curr) // 2
        curr_target = target_frames_list[idx]
        buf_frames = len(stitched) // 2

        tail_avail = max(0, buf_frames - cursor_frame)
        actual_xfade = min(xfade_frames_req, tail_avail, max(0, curr_frames - 1))
        actual_xfade = 0 if actual_xfade < 2 else actual_xfade

        if actual_xfade >= 2:
            denom = float(actual_xfade - 1)
            for f in range(actual_xfade):
                t = f / denom
                fade_out = math.cos(0.5 * math.pi * t)
                fade_in = math.sin(0.5 * math.pi * t)
                dst_i = (cursor_frame + f) * 2
                src_i = f * 2
                stitched[dst_i] = stitched[dst_i] * fade_out + curr[src_i] * fade_in
                stitched[dst_i + 1] = stitched[dst_i + 1] * fade_out + curr[src_i + 1] * fade_in

        # Trim any leftover tail beyond cursor_frame + actual_xfade before appending remainder
        cut_end = (cursor_frame + actual_xfade) * 2
        if len(stitched) > cut_end:
            del stitched[cut_end:]

        if curr_frames > actual_xfade:
            stitched.extend(curr[actual_xfade * 2 :])

        seam_records.append((idx, cursor_frame, actual_xfade))
        cursor_frame += curr_target

    # Ensure exact total length matches sum of target_frames (in case last segment had extra tail)
    expected_total_frames = sum(target_frames_list)
    if len(stitched) > expected_total_frames * 2:
        del stitched[expected_total_frames * 2 :]

    # 4. Soft peak limiter (guarantees peak < 0.99 and zero NaN/Inf)
    peak_linear = _apply_soft_limiter(stitched)
    rms_linear, _ = _compute_rms_and_peak(stitched)
    peak_dbfs = 20.0 * math.log10(max(peak_linear, 1e-6))
    rms_dbfs = 20.0 * math.log10(max(rms_linear, 1e-6))

    # 5. Measure objective seam continuity metrics across all seams
    seams: list[dict[str, Any]] = []
    for seam_idx, seam_start, actual_xfade in seam_records:
        seams.append(
            _compute_seam_metrics(
                stitched,
                seam_start,
                sample_rate=sample_rate,
                seam_index=seam_idx,
                from_stage=str(stage_plans[seam_idx - 1].get("tag") or f"Stage {seam_idx}"),
                to_stage=str(stage_plans[seam_idx].get("tag") or f"Stage {seam_idx + 1}"),
                actual_crossfade_frames=actual_xfade,
            )
        )

    if seams:
        mean_smoothness = sum(s["seam_smoothness_score"] for s in seams) / float(len(seams))
        min_smoothness = min(s["seam_smoothness_score"] for s in seams)
        max_loudness_jump = max(s["loudness_jump_db"] for s in seams)
        max_spectral_jump = max(s["spectral_jump"] for s in seams)
    else:
        mean_smoothness = 100.0
        min_smoothness = 100.0
        max_loudness_jump = 0.0
        max_spectral_jump = 0.0

    # 6. Encode final stitched audio
    saved_path = _encode_audio_stereo_f32(
        stitched,
        Path(output_path),
        sample_rate=sample_rate,
        audio_format=audio_format,
    )
    total_frames = len(stitched) // 2

    return {
        "output_path": str(saved_path),
        "audio_format": saved_path.suffix.lstrip(".").lower(),
        "sample_rate": sample_rate,
        "channels": 2,
        "total_frames": total_frames,
        "total_duration_seconds": round(total_frames / float(sample_rate), 4),
        "crossfade_seconds": float(crossfade_seconds),
        "peak_linear": round(peak_linear, 6),
        "peak_dbfs": round(peak_dbfs, 2),
        "rms_dbfs": round(rms_dbfs, 2),
        "segment_gains_db": applied_gains_db,
        "seams": seams,
        "mean_seam_smoothness": round(mean_smoothness, 2),
        "min_seam_smoothness": round(min_smoothness, 2),
        "max_loudness_jump_db": round(max_loudness_jump, 3),
        "max_spectral_jump": round(max_spectral_jump, 4),
    }


def _resolve_abc_skeleton_with_meta(
    composition: dict[str, Any],
    full_abc_skeleton: str | None,
) -> tuple[str | None, list[dict[str, Any]] | None]:
    """Return (abc_text, optional_sections_meta) from provided skeleton, abc_skeleton generator, or comp['score']."""
    if full_abc_skeleton and full_abc_skeleton.strip():
        return full_abc_skeleton.strip(), None

    try:
        from . import abc_skeleton  # type: ignore

        gen_fn = getattr(abc_skeleton, "generate_abc_skeleton", None)
        if callable(gen_fn):
            generated = gen_fn(composition)
            if isinstance(generated, str) and generated.strip():
                return generated.strip(), None
            if isinstance(generated, dict):
                sections_meta = (
                    generated.get("sections")
                    if isinstance(generated.get("sections"), list)
                    else None
                )
                for key in ("abc", "score", "score_abc"):
                    val = generated.get(key)
                    if isinstance(val, str) and val.strip():
                        return val.strip(), sections_meta
    except ImportError:
        pass

    comp_score = str(composition.get("score") or "").strip()
    return (comp_score or None), None


def _resolve_abc_skeleton(composition: dict[str, Any], full_abc_skeleton: str | None) -> str | None:
    """Return provided ABC skeleton, lazily generate via abc_skeleton if installed, or fallback to comp score."""
    abc_text, _ = _resolve_abc_skeleton_with_meta(composition, full_abc_skeleton)
    return abc_text


def _build_combined_plan_caption(composition: dict[str, Any], stage_plans: list[dict[str, Any]]) -> str:
    """Build a unified summary caption for `.meta.json` (compatible with evaluate_track)."""
    dna = _extract_global_dna(composition)
    parts: list[str] = [dna["style_en"]]
    if dna["modes"]:
        parts.append(f"in {', '.join(dna['modes'])}")
    if dna["motifs"]:
        parts.append(f"built around a {', '.join(dna['motifs'])}")

    inst = dna["instruments"]
    inst_bits: list[str] = []
    for role, prefix in (
        ("lead", "led by"),
        ("harmony", "layered with"),
        ("bass", "anchored by"),
        ("rhythm", "with"),
        ("texture", "textured with"),
    ):
        if inst[role]:
            inst_bits.append(f"{prefix} {', '.join(inst[role])}")
    if inst_bits:
        parts.append(", ".join(inst_bits))

    if dna["emotions"]:
        parts.append(f"{', '.join(dna['emotions'])} mood")
    if dna["atmospheres"]:
        parts.append(f"evoking {', '.join(dna['atmospheres'])}")
    if dna["mixing"]:
        parts.append(f"production featuring {', '.join(dna['mixing'])}")

    stage_tags = [
        f"{p['tag']}: {p['cue']}" if p.get("cue") else str(p["tag"])
        for p in stage_plans
    ]
    if stage_tags:
        parts.append(f"Segmented arrangement ({'; '.join(stage_tags)})")
    if dna["instrumental"]:
        parts.append("instrumental")

    return ". ".join(p.strip().rstrip(". ") for p in parts if p and p.strip()) + "."


def generate_segmented_track(
    manager: AceMusicManager,
    composition: dict[str, Any],
    output_path: Path,
    *,
    mode: str = "independent",
    seed: int | None = None,
    crossfade_seconds: float = 0.65,
    sampler: str = "midpoint",
    steps: int = 16,
    audio_format: str = "mp3",
    full_abc_skeleton: str | None = None,
    progress_cb: Callable[[str], None] | None = None,
    work_dir: Path | None = None,
    pad_seconds: float = 2.0,
    sample_rate: int = 44100,
) -> dict[str, Any]:
    """Generate each stage independently (or ABC score-guided) and stitch on exact bar boundaries."""
    if mode not in ("independent", "score_guided"):
        raise ValueError(f"Unsupported segmented mode '{mode}'. Choose 'independent' or 'score_guided'.")

    out_path = Path(output_path).expanduser().resolve()
    fmt = (audio_format or out_path.suffix.lstrip(".") or "mp3").lower()
    if fmt not in SUPPORTED_AUDIO_FORMATS:
        raise ValueError(f"Unsupported audio format '{fmt}'. Choose {', '.join(SUPPORTED_AUDIO_FORMATS)}.")
    if out_path.suffix.lower().lstrip(".") != fmt:
        out_path = out_path.with_suffix(f".{fmt}")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    stage_plans = plan_segmented_stages(
        composition,
        pad_seconds=pad_seconds,
        crossfade_seconds=crossfade_seconds,
    )

    if seed is not None:
        base_seed = int(seed)
    elif composition.get("seed") not in (None, ""):
        base_seed = int(composition["seed"])
    else:
        base_seed = random.SystemRandom().randint(1000, 999999)

    resolved_abc: str | None = None
    if mode == "score_guided":
        resolved_abc, skeleton_sections = _resolve_abc_skeleton_with_meta(composition, full_abc_skeleton)
        if resolved_abc:
            effective_pad = max(float(pad_seconds), float(crossfade_seconds))
            for idx, stg_plan in enumerate(stage_plans):
                abc_slice = slice_abc_for_section(resolved_abc, idx)
                stg_plan["abc_slice"] = abc_slice
                actual_bars = _estimate_abc_score_bars(abc_slice) if abc_slice else 0
                if (
                    actual_bars <= 0
                    and skeleton_sections
                    and idx < len(skeleton_sections)
                    and isinstance(skeleton_sections[idx], dict)
                ):
                    try:
                        actual_bars = int(skeleton_sections[idx].get("bar_count") or 0)
                    except (TypeError, ValueError):
                        actual_bars = 0
                if actual_bars > 0:
                    spb = float(stg_plan["sec_per_bar"])
                    stg_plan["bar_count"] = actual_bars
                    stg_plan["target_seconds"] = round(actual_bars * spb, 4)
                    stg_plan["render_duration"] = max(12.0, round(stg_plan["target_seconds"] + effective_pad, 2))

            bar_cursor = 1
            time_cursor = 0.0
            for stg_plan in stage_plans:
                bc = int(stg_plan["bar_count"])
                spb = float(stg_plan["sec_per_bar"])
                stg_plan["start_bar"] = bar_cursor
                stg_plan["end_bar"] = bar_cursor + bc - 1
                stg_plan["start_seconds"] = round(time_cursor, 4)
                bar_cursor += bc
                time_cursor += bc * spb

    if work_dir is not None:
        segments_dir = Path(work_dir).expanduser().resolve()
    else:
        segments_dir = out_path.parent / f"{out_path.stem}_segments"
    segments_dir.mkdir(parents=True, exist_ok=True)

    instrumental = bool(composition.get("instrumental", True))
    language = None if instrumental else (str(composition.get("language") or "").strip() or None)

    t0 = time.monotonic()
    segment_paths: list[Path] = []
    segment_seeds: list[int] = []
    segment_sessions: list[str | None] = []
    total_stages = len(stage_plans)

    for idx, stg_plan in enumerate(stage_plans):
        seg_seed = base_seed + idx * 17
        segment_seeds.append(seg_seed)
        seg_slug = _slugify(stg_plan["tag"])
        seg_dest = segments_dir / f"seg_{idx + 1:02d}_{seg_slug}.{fmt}"

        safe_tag = _sanitize_bracket_text(str(stg_plan.get("tag") or "")) or f"Section {idx + 1}"
        safe_cue = _sanitize_bracket_text(str(stg_plan.get("cue") or ""))
        header = f"[{safe_tag} - {safe_cue}]" if safe_cue else f"[{safe_tag}]"
        stage_lyrics = str(stg_plan.get("lyrics") or "").strip()
        seg_lyrics = f"{header}\n{stage_lyrics}" if (not instrumental and stage_lyrics) else header

        use_score = stg_plan.get("abc_slice") if mode == "score_guided" else None
        use_abc = bool(mode == "score_guided" and use_score)

        if progress_cb:
            progress_cb(
                f"[{idx + 1}/{total_stages}] Rendering {stg_plan['tag']} "
                f"({stg_plan['bar_count']} bars, {stg_plan['render_duration']:.1f}s, seed={seg_seed})"
            )

        def _seg_cb(msg: str, _i: int = idx, _tag: str = stg_plan["tag"]) -> None:
            if progress_cb:
                progress_cb(f"[{_i + 1}/{total_stages} {_tag}] {msg}")

        gen_kwargs: dict[str, Any] = {
            "caption": stg_plan["section_caption"],
            "output_path": seg_dest,
            "lyrics": seg_lyrics,
            "duration": stg_plan["render_duration"],
            "bpm": stg_plan["bpm"],
            "keyscale": stg_plan["keyscale"],
            "timesignature": stg_plan["timesignature"],
            "seed": seg_seed,
            "language": language,
            "abc": use_abc,
            "plan_caption": stg_plan["section_caption"],
            "plan_caption_prompt": True,
            "sampler": sampler,
            "steps": steps,
            "audio_format": fmt,
            "progress_cb": _seg_cb if progress_cb else None,
        }
        if use_score:
            gen_kwargs["score"] = use_score

        res = manager.generate(**gen_kwargs)
        if hasattr(res, "output_path"):
            actual_seg_path = Path(res.output_path)
            segment_sessions.append(getattr(res, "session_id", None))
        elif isinstance(res, dict) and res.get("output_path"):
            actual_seg_path = Path(res["output_path"])
            segment_sessions.append(res.get("session_id"))
        else:
            actual_seg_path = seg_dest
            segment_sessions.append(None)
        segment_paths.append(actual_seg_path)

    if progress_cb:
        progress_cb(f"Stitching {total_stages} segments with {crossfade_seconds:.2f}s equal-power crossfades")

    stitch_result = stitch_audio_segments(
        segment_paths,
        stage_plans,
        out_path,
        crossfade_seconds=crossfade_seconds,
        sample_rate=sample_rate,
        audio_format=fmt,
    )
    elapsed = time.monotonic() - t0

    first_plan = stage_plans[0]
    total_dur = stitch_result["total_duration_seconds"]
    combined_caption = _build_combined_plan_caption(composition, stage_plans)

    plan_summary: dict[str, Any] = {
        "bpm": first_plan["bpm"],
        "keyscale": first_plan["keyscale"],
        "timesignature": _timesignature_str(first_plan["timesignature"]),
        "duration": total_dur,
        "language": "zxx" if instrumental else (language or ""),
        "caption": combined_caption,
        "mode": mode,
        "stage_count": total_stages,
        "total_bars": sum(p["bar_count"] for p in stage_plans),
    }

    seam_metrics: dict[str, Any] = {
        "seams": stitch_result["seams"],
        "mean_seam_smoothness": stitch_result["mean_seam_smoothness"],
        "min_seam_smoothness": stitch_result["min_seam_smoothness"],
        "max_loudness_jump_db": stitch_result["max_loudness_jump_db"],
        "max_spectral_jump": stitch_result["max_spectral_jump"],
    }

    final_output_path = Path(stitch_result["output_path"])
    meta_path = final_output_path.with_suffix(".meta.json")

    metadata: dict[str, Any] = {
        "mode": mode,
        "output_path": str(final_output_path),
        "metadata_path": str(meta_path),
        "audio_format": stitch_result["audio_format"],
        "seed": base_seed,
        "segment_seeds": segment_seeds,
        "segment_sessions": segment_sessions,
        "stage_plans": stage_plans,
        "seam_metrics": seam_metrics,
        "stitch_summary": stitch_result,
        "elapsed_seconds": round(elapsed, 2),
        "segment_files": [str(p) for p in segment_paths],
        "segments_dir": str(segments_dir),
        "total_duration_seconds": total_dur,
        "duration_seconds": total_dur,
        "caption": combined_caption,
        "plan": plan_summary,
    }
    if mode == "score_guided" and resolved_abc:
        metadata["full_abc_skeleton"] = resolved_abc

    meta_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")

    if progress_cb:
        progress_cb(
            f"Saved segmented track {final_output_path.name} "
            f"({total_dur:.2f}s, mean seam smoothness {seam_metrics['mean_seam_smoothness']:.1f}/100)"
        )

    return metadata
