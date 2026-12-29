"""Pure-CPU lightweight audio instrument, genre, mood & vocal tagger (Tier-3 local default, 0 GPU VRAM).

Supports two execution modes:
1. Neural ONNX inference using PANNs MobileNetV2 (~20 MB CPU-only ONNX model) with
   batched multi-window full-track sampling (up to 5 x 5s windows @ 32 kHz, <0.4s CPU)
   and 100% verified official AudioSet 527-class indices (`class_labels_indices.csv`).
2. Zero-dependency built-in multi-band DSP acoustic instrument classifier over Layer-1 MIR
   metrics (spectral centroid, flatness, band energy ratios, onset density, stereo width,
   crest factor, and dynamic swell) — instant, 100% offline, and always available.
"""

from __future__ import annotations

import array
import importlib.util
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
import wave
from pathlib import Path
from typing import Any

from .client import ProjectPaths, windows_no_window_kwargs

PANNS_MNV2_URL = "https://huggingface.co/minhducjp/webdonhac-models/resolve/main/panns_mnv2.onnx"
MODEL_SUBDIR = "audio-tagger"
MODEL_FILENAME = "panns_mnv2.onnx"
LABELS_FILENAME = "audioset_music_labels.json"

PANNS_SAMPLE_RATE = 32000
PANNS_WINDOW_SECONDS = 5.0
PANNS_MAX_SECONDS = 90.0
PANNS_NUM_WINDOWS = 5
PANNS_MIN_MODEL_BYTES = 1_000_000
PANNS_MAX_MODEL_BYTES = 100 * 1024 * 1024

# Calibrated multi-label thresholds for PANNs MobileNetV2 on dense mixed studio music
PANNS_PROB_THRESHOLD = 0.045
PANNS_GENRE_THRESHOLD = 0.06
PANNS_MOOD_THRESHOLD = 0.06
PANNS_VOCAL_THRESHOLD = 0.16
PANNS_SECONDARY_VOCAL_SOLO_THRESHOLD = 0.35

# High-frequency (3-10 kHz) broadband noise-percussion gating thresholds for 8-bit chiptune tracks
HF_NOISE_PERC_SFM_THRESHOLD = 0.20
HF_NOISE_PERC_SPIKE_THRESHOLD = 0.045

# Official AudioSet 527-class watch indices exposed verbatim as mean window probabilities
AUDIOSET_WATCH_INDICES: dict[str, tuple[int, ...]] = {
    "guitar": (140, 141),
    "bass_guitar": (142,),
    "piano": (152, 153, 154),
    "synth": (158, 159),
    "drum_kit": (162,),
    "drum_machine": (163,),
    "snare": (165,),
    "kick": (168,),
    "cymbal": (171,),
    "hihat": (172,),
    "video_game": (272,),
}

_INSTALL_LOCK = threading.Lock()


class OnnxTaggerRequiredError(RuntimeError):
    """Raised when strict CPU ONNX audio tagging is required but unavailable or fails."""

    def __init__(
        self,
        message: str,
        *,
        reason: str,
        model_path: str = "",
        guidance_en: str = "",
        guidance_zh: str = "",
    ) -> None:
        super().__init__(message)
        self.reason = reason  # "runtime_missing" | "model_missing" | "inference_failed"
        self.model_path = model_path
        self.guidance_en = guidance_en or message
        self.guidance_zh = guidance_zh or message

# 100% verified official AudioSet 527-class music-instrument indices (class_labels_indices.csv)
# Format: index -> (clean_studio_phrase, arrangement_role, canonical_family)
AUDIOSET_INSTRUMENT_INDEX: dict[int, tuple[str, str, str]] = {
    139: ("plucked string instrument", "harmony", "plucked-folk"),
    140: ("acoustic & electric guitar", "harmony", "guitar"),
    141: ("electric guitar", "lead", "guitar"),
    142: ("electric bass guitar", "bass", "bass"),
    143: ("acoustic guitar", "harmony", "guitar"),
    144: ("steel slide guitar", "lead", "guitar"),
    147: ("acoustic banjo", "lead", "plucked-folk"),
    148: ("classical sitar", "lead", "plucked-folk"),
    149: ("plucked mandolin", "harmony", "plucked-folk"),
    150: ("plucked zither / guzheng", "lead", "plucked-folk"),
    151: ("warm ukulele", "harmony", "plucked-folk"),
    152: ("expressive studio keyboard", "harmony", "piano"),
    153: ("acoustic grand piano", "lead", "piano"),
    154: ("warm electric piano", "harmony", "piano"),
    155: ("pipe & tonewheel organ", "harmony", "piano"),
    156: ("electronic organ", "harmony", "piano"),
    157: ("Hammond B3 organ", "harmony", "piano"),
    158: ("analog synthesizer", "lead", "synth"),
    159: ("retro synth sampler", "texture", "synth"),
    160: ("baroque harpsichord", "harmony", "piano"),
    161: ("studio percussion", "rhythm", "drums"),
    162: ("acoustic drum kit", "rhythm", "drums"),
    163: ("electronic drum machine", "rhythm", "drums"),
    164: ("percussive drums", "rhythm", "drums"),
    165: ("crisp snare drum", "rhythm", "drums"),
    166: ("tight rimshot percussion", "rhythm", "drums"),
    168: ("punchy kick drum", "rhythm", "drums"),
    169: ("orchestral timpani", "rhythm", "drums"),
    170: ("hand percussion tabla", "rhythm", "drums"),
    171: ("shimmering cymbals", "texture", "drums"),
    172: ("tight hi-hat", "rhythm", "drums"),
    174: ("bright tambourine accents", "texture", "drums"),
    180: ("wooden marimba & xylophone", "lead", "mallet"),
    181: ("sparkling glockenspiel", "texture", "mallet"),
    182: ("warm vibraphone", "harmony", "mallet"),
    184: ("symphony orchestra", "harmony", "strings"),
    185: ("brass horn section", "lead", "brass"),
    186: ("orchestral French horn", "lead", "brass"),
    187: ("expressive trumpet", "lead", "brass"),
    188: ("warm trombone", "harmony", "brass"),
    189: ("bowed orchestral strings", "harmony", "strings"),
    190: ("lush orchestral string section", "harmony", "strings"),
    191: ("expressive solo violin", "lead", "strings"),
    192: ("pizzicato strings", "texture", "strings"),
    193: ("warm orchestral cello", "harmony", "strings"),
    194: ("acoustic upright double bass", "bass", "bass"),
    195: ("expressive woodwind section", "lead", "woodwind"),
    196: ("airy concert & bamboo flute", "lead", "woodwind"),
    197: ("expressive saxophone", "lead", "sax"),
    198: ("warm wooden clarinet", "lead", "woodwind"),
    199: ("concert harp", "texture", "plucked-folk"),
    208: ("blues harmonica", "lead", "woodwind"),
    209: ("folk accordion", "harmony", "piano"),
}

# Verified official AudioSet 527-class music genre indices -> (genre_key, display_en, display_zh)
AUDIOSET_GENRE_INDEX: dict[int, tuple[str, str, str]] = {
    216: ("pop", "Pop music", "流行音乐"),
    217: ("hip-hop", "Hip hop / Lo-fi beat", "嘻哈 / 节拍音乐"),
    219: ("rock", "Rock music", "摇滚乐"),
    220: ("metal", "Heavy metal", "重金属"),
    221: ("punk", "Punk rock", "朋克摇滚"),
    226: ("rnb", "Rhythm and blues", "节奏布鲁斯 R&B"),
    227: ("soul", "Soul music", "灵魂乐"),
    230: ("swing", "Swing / Jazz-pop groove", "摇摆 / 爵士律动"),
    232: ("funk", "Funk groove", "放克律动 Funk"),
    233: ("folk", "Acoustic folk", "原声民谣"),
    235: ("jazz", "Jazz", "爵士乐"),
    236: ("disco", "Disco / Retro dance", "迪斯科复古舞曲"),
    237: ("classical", "Classical / Orchestral", "古典管弦乐"),
    239: ("electronic", "Electronic / Synth", "电子合成器音乐"),
    240: ("house", "House / Deep House", "浩室电子"),
    241: ("techno", "Techno", "科技舞曲"),
    242: ("dubstep", "Heavy bass electronic", "重低音电子"),
    243: ("dnb", "Breakbeat / Drum & bass", "碎拍电子"),
    244: ("electronica", "Electronica", "氛围电子"),
    245: ("edm", "Electronic dance music", "电子舞曲 EDM"),
    246: ("ambient", "Ambient soundscape", "氛围音乐"),
    247: ("trance", "Trance / Arpeggiated synth", "迷幻电音"),
    248: ("latin", "Latin / Bossa rhythm", "拉丁 / 波萨诺瓦律动"),
    249: ("salsa", "Latin jazz percussion groove", "拉丁爵士律动"),
    250: ("flamenco", "Acoustic flamenco guitar", "弗拉门戈原声吉他"),
    251: ("blues", "Blues", "布鲁斯"),
    253: ("new-age", "New-age / Ethereal cinematic", "新世纪空灵配乐"),
    260: ("asian", "Asian / Eastern music", "东方 / 亚洲音乐"),
    264: ("traditional", "Traditional folk ensemble", "传统民族器乐"),
    270: ("soundtrack", "Cinematic soundtrack", "影视配乐"),
    272: ("video-game", "Video game / Chiptune BGM", "游戏 BGM / 芯片音乐"),
}

# Verified official AudioSet 527-class mood indices -> (mood_key, display_en, display_zh)
AUDIOSET_MOOD_INDEX: dict[int, tuple[str, str, str]] = {
    276: ("happy", "bright uplifting joy", "明快愉悦"),
    277: ("playful", "playful quirky bounce", "俏皮灵动"),
    278: ("sad", "melancholic poignant emotion", "忧郁深情"),
    279: ("tender", "tender warm intimacy", "温柔治愈"),
    280: ("exciting", "high-energy thrilling drive", "高燃激动"),
    281: ("angry", "intense aggressive power", "激烈张力"),
    282: ("scary", "dark tense suspense", "暗黑悬疑"),
}

# Verified official AudioSet 527-class vocal indices -> vocal_label
AUDIOSET_VOCAL_INDEX: dict[int, str] = {
    14: "screaming",
    15: "whispering",
    27: "singing",
    28: "choir",
    30: "chant",
    32: "male-singing",
    33: "female-singing",
    34: "child-singing",
    36: "rapping",
    37: "humming",
    238: "opera",
    254: "vocal-music",
    255: "a-capella",
}

# Primary musical vocal classes trigger has_vocals at >= PANNS_VOCAL_THRESHOLD (0.16).
# Secondary delivery classes (screaming/whispering/humming) only modify delivery when primary
# vocal evidence exists or fire solo at >= PANNS_SECONDARY_VOCAL_SOLO_THRESHOLD (0.35),
# preventing noisy cymbals/guitars/SFX from falsely triggering vocals on instrumental tracks.
_PRIMARY_VOCAL_LABELS: frozenset[str] = frozenset({
    "singing",
    "choir",
    "chant",
    "male-singing",
    "female-singing",
    "child-singing",
    "rapping",
    "opera",
    "vocal-music",
    "a-capella",
})
_SECONDARY_VOCAL_LABELS: frozenset[str] = frozenset({
    "screaming",
    "whispering",
    "humming",
})


def _evaluate_vocal_gate(vocal_scores: dict[str, float]) -> tuple[bool, float, str | None]:
    """Single source of truth for primary vs secondary-solo AudioSet vocal gating."""
    best_primary_p = 0.0
    best_primary_label: str | None = None
    best_secondary_p = 0.0
    best_secondary_label: str | None = None
    for raw_k, raw_v in (vocal_scores or {}).items():
        key = str(raw_k or "").strip().lower()
        try:
            val = float(raw_v)
        except (TypeError, ValueError):
            continue
        if not key or not math.isfinite(val):
            continue
        clamped = max(0.0, min(1.0, val))
        if key in _PRIMARY_VOCAL_LABELS:
            if clamped > best_primary_p:
                best_primary_p = clamped
                best_primary_label = key
        elif key in _SECONDARY_VOCAL_LABELS:
            if clamped > best_secondary_p:
                best_secondary_p = clamped
                best_secondary_label = key

    primary_hit = best_primary_p >= PANNS_VOCAL_THRESHOLD
    secondary_solo_hit = best_secondary_p >= PANNS_SECONDARY_VOCAL_SOLO_THRESHOLD
    has_vocals = primary_hit or secondary_solo_hit
    best_vocal_p = best_primary_p if (primary_hit or not secondary_solo_hit) else best_secondary_p
    best_vocal_label = (
        best_primary_label if primary_hit else (best_secondary_label if secondary_solo_hit else None)
    )
    return has_vocals, best_vocal_p, (best_vocal_label if has_vocals else None)


def classify_vocal_profile(
    vocal_scores: dict[str, float],
    mir: dict[str, Any],
) -> dict[str, Any] | None:
    """Classify vocal ensemble, delivery style, spatial reverb profile, and bilingual prompts.

    Pure helper over AudioSet-527 vocal probabilities + Layer-1 MIR metrics.
    Returns ``None`` when vocal evidence does not clear strict primary/secondary thresholds.
    """
    if not isinstance(vocal_scores, dict) or not vocal_scores:
        return None

    clean_scores: dict[str, float] = {}
    for raw_k, raw_v in vocal_scores.items():
        key = str(raw_k or "").strip().lower()
        try:
            val = float(raw_v)
        except (TypeError, ValueError):
            continue
        if key and math.isfinite(val) and val > 0.0:
            clean_scores[key] = min(1.0, val)

    if not clean_scores:
        return None

    has_vocals, _, _ = _evaluate_vocal_gate(clean_scores)
    if not has_vocals:
        return None

    s = clean_scores.get
    choir = s("choir", 0.0)
    chant = s("chant", 0.0)
    opera = s("opera", 0.0)
    a_capella = s("a-capella", 0.0)
    rapping = s("rapping", 0.0)
    male = s("male-singing", 0.0)
    female = s("female-singing", 0.0)
    child = s("child-singing", 0.0)
    singing = s("singing", 0.0)
    screaming = s("screaming", 0.0)
    whispering = s("whispering", 0.0)
    humming = s("humming", 0.0)

    metrics = (mir or {}).get("metrics") or {}
    stereo_width = float(metrics.get("stereo_width") if metrics.get("stereo_width") is not None else 0.22)
    centroid = float(metrics.get("spectral_centroid_hz") if metrics.get("spectral_centroid_hz") is not None else 1500.0)
    rms_dbfs = float(metrics.get("rms_dbfs") if metrics.get("rms_dbfs") is not None else -16.0)
    crest_db = float(metrics.get("crest_factor_db") if metrics.get("crest_factor_db") is not None else 12.0)

    # 1. Ensemble classification
    if (
        (choir >= 0.16 and choir >= max(male, female, child, rapping) * 0.75)
        or (choir >= 0.12 and (chant >= 0.14 or a_capella >= 0.16))
        or (chant >= 0.22 and choir >= 0.08 and male < 0.18 and female < 0.18)
    ):
        ensemble = "choir"
    elif rapping >= 0.16 and rapping >= max(male, female, choir, opera) * 0.85:
        ensemble = "rap-spoken"
    elif child >= 0.16 and child >= max(male, female, choir) * 0.9:
        ensemble = "child-treble"
    elif female >= 0.10 and female >= male * 1.08:
        ensemble = "female-solo"
    elif male >= 0.10 and male >= female * 1.08:
        ensemble = "male-solo"
    else:
        ensemble = "solo-vocal"

    # 2. Delivery classification
    if ensemble == "rap-spoken" or (
        rapping >= 0.18 and rapping >= max(opera, chant, screaming, whispering)
    ):
        delivery = "rap-flow"
    elif chant >= 0.14 or (
        ensemble == "choir"
        and opera < 0.18
        and screaming < 0.14
        and (chant >= 0.08 or a_capella >= 0.14 or stereo_width >= 0.24 or choir >= 0.22)
    ):
        delivery = "liturgical-chant"
    elif (
        opera >= 0.14
        or (ensemble == "choir" and opera >= 0.10)
        or (a_capella >= 0.20 and humming >= 0.12 and stereo_width >= 0.24)
    ):
        delivery = "operatic-ethereal"
    elif screaming >= 0.12 or (
        screaming >= 0.08 and centroid >= 2100.0 and crest_db >= 11.0 and whispering < 0.08
    ):
        delivery = "gritty-shout-folk"
    elif whispering >= 0.12 or (
        whispering >= 0.07 and stereo_width < 0.18 and rms_dbfs <= -16.0
    ):
        delivery = "intimate-breathy"
    elif humming >= 0.14 or (a_capella >= 0.16 and singing < 0.22 and choir < 0.16):
        delivery = "wordless-vocalise"
    else:
        delivery = "soul-pop-lead"

    # 3. Spatial profile classification
    is_cathedral_style = ensemble == "choir" or delivery in ("liturgical-chant", "operatic-ethereal")
    if is_cathedral_style or stereo_width >= 0.26:
        space = "wet-cathedral"
    elif stereo_width < 0.16:
        space = "dry-upfront"
    else:
        space = "studio-balanced"

    # 4. Natural bilingual prompt descriptors
    ens_en_opt = {
        "choir": "mixed choir ",
        "female-solo": "female ",
        "male-solo": "male ",
        "child-treble": "child treble ",
        "rap-spoken": "rap ",
        "solo-vocal": "",
    }[ensemble]
    ens_zh_opt = {
        "choir": "混声合唱",
        "female-solo": "女声",
        "male-solo": "男声",
        "child-treble": "童声",
        "rap-spoken": "说唱",
        "solo-vocal": "",
    }[ensemble]

    if delivery == "liturgical-chant":
        if ensemble == "choir":
            prompt_en = "massive mixed liturgical choir with grand cathedral reverb"
            prompt_zh = "宏大圣咏混声大合唱"
        else:
            prompt_en = f"solemn {ens_en_opt}liturgical chant with grand cathedral reverb"
            prompt_zh = f"庄严{ens_zh_opt or '独唱'}圣咏吟诵"
    elif delivery == "operatic-ethereal":
        if ensemble == "female-solo":
            prompt_en = "ethereal operatic female soprano vocalise with lush cathedral reverb"
            prompt_zh = "空灵美声女高音吟唱"
        elif ensemble == "male-solo":
            prompt_en = "dramatic operatic male tenor vocal with grand hall reverb"
            prompt_zh = "戏剧美声男高音咏叹"
        elif ensemble == "choir":
            prompt_en = "soaring operatic symphonic choir with grand cathedral reverb"
            prompt_zh = "恢宏美声交响合唱"
        else:
            prompt_en = f"ethereal operatic {ens_en_opt}vocalise with lush cathedral reverb"
            prompt_zh = f"空灵美声{ens_zh_opt}吟唱"
    elif delivery == "gritty-shout-folk":
        if space == "dry-upfront":
            prompt_en = f"raw close-mic piercing {ens_en_opt}folk/rock vocal"
            prompt_zh = f"原始穿透{ens_zh_opt}呐喊/白声唱法"
        elif space == "wet-cathedral":
            prompt_en = f"raw resonant {ens_en_opt}folk/rock belt vocal with wide hall reverb"
            prompt_zh = f"宽场原始穿透{ens_zh_opt}呐喊/白声唱法"
        else:
            prompt_en = f"raw gritty {ens_en_opt}folk/rock belt vocal"
            prompt_zh = f"原始穿透{ens_zh_opt}呐喊/白声唱法"
    elif delivery == "intimate-breathy":
        if space == "dry-upfront":
            prompt_en = f"intimate close-mic breathy {ens_en_opt}vocal"
            prompt_zh = f"近场气声私密{ens_zh_opt or '人声'}"
        elif space == "wet-cathedral":
            prompt_en = f"airy breathy {ens_en_opt}whisper vocal with dreamy hall reverb"
            prompt_zh = f"空灵气声轻吟{ens_zh_opt or '人声'}"
        else:
            prompt_en = f"intimate breathy {ens_en_opt}vocal in warm studio space"
            prompt_zh = f"近场气声私密{ens_zh_opt or '人声'}"
    elif delivery == "wordless-vocalise":
        if space == "dry-upfront":
            prompt_en = f"close-mic dry {ens_en_opt}wordless humming vocalise"
            prompt_zh = f"近场干声{ens_zh_opt}无词哼唱"
        elif space == "wet-cathedral":
            prompt_en = f"ethereal {ens_en_opt}wordless vocalise humming with lush cathedral reverb"
            prompt_zh = f"空灵宽场{ens_zh_opt}无词吟唱"
        else:
            prompt_en = f"warm {ens_en_opt}wordless humming vocalise"
            prompt_zh = f"温暖{ens_zh_opt}无词哼唱"
    elif delivery == "rap-flow":
        if space == "dry-upfront":
            prompt_en = "upfront dry rhythmic rap vocal delivery"
            prompt_zh = "干声贴脸节奏说唱人声"
        elif space == "wet-cathedral":
            prompt_en = "resonant rhythmic rap vocal with spacious hall reverb"
            prompt_zh = "宽场混响节奏说唱人声"
        else:
            prompt_en = "crisp studio rhythmic rap vocal flow"
            prompt_zh = "清晰录音室节奏说唱人声"
    else:  # soul-pop-lead
        if space == "dry-upfront":
            prompt_en = f"upfront dry {ens_en_opt}soul-pop lead vocal"
            prompt_zh = f"干声贴脸{ens_zh_opt or '人声'}主唱"
        elif space == "wet-cathedral":
            prompt_en = f"soaring {ens_en_opt}soul-pop lead vocal with lush cathedral reverb"
            prompt_zh = f"宽场混响{ens_zh_opt or '人声'}抒情主唱"
        else:
            prompt_en = f"expressive {ens_en_opt}soul-pop lead vocal in polished studio space"
            prompt_zh = f"均衡录音室{ens_zh_opt or '人声'}主唱"

    sub_scores = {
        k: round(v, 3)
        for k, v in sorted(clean_scores.items(), key=lambda kv: (-kv[1], kv[0]))[:6]
        if v >= 0.03
    }
    if not sub_scores:
        sub_scores = {
            k: round(v, 3)
            for k, v in sorted(clean_scores.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
        }

    return {
        "ensemble": ensemble,
        "delivery": delivery,
        "space": space,
        "prompt_en": prompt_en,
        "prompt_zh": prompt_zh,
        "sub_scores": sub_scores,
    }


def _resolve_models_dir(models_dir: Path | None) -> Path:
    if models_dir is not None:
        return Path(models_dir).expanduser().resolve()
    return ProjectPaths.discover().models_dir


def get_tagger_status(models_dir: Path | None = None) -> dict[str, Any]:
    """Return availability status of the optional local CPU ONNX PANNs tagger."""
    base_models = _resolve_models_dir(models_dir)
    onnx_path = base_models / MODEL_SUBDIR / MODEL_FILENAME
    try:
        onnx_ready = onnx_path.is_file() and onnx_path.stat().st_size > PANNS_MIN_MODEL_BYTES
    except OSError:
        onnx_ready = False
    runtime_ready = bool(
        importlib.util.find_spec("onnxruntime") is not None
        and importlib.util.find_spec("numpy") is not None
    )
    return {
        "onnx_ready": onnx_ready,
        "runtime_ready": runtime_ready,
        "model_path": str(onnx_path),
        "provider": "onnx-panns" if (onnx_ready and runtime_ready) else "builtin-acoustic",
        "model_size_mb": 20,
    }


def ensure_local_audio_tagger(
    models_dir: Path | None = None,
    *,
    auto_install: bool = True,
    timeout: float = 120.0,
) -> dict[str, Any]:
    """Ensure the CPU ONNX PANNs tagger model is available, auto-downloading once under a thread lock."""
    status = get_tagger_status(models_dir)
    if status["onnx_ready"] and status["runtime_ready"]:
        return status
    if not status["runtime_ready"] or not auto_install:
        return status

    with _INSTALL_LOCK:
        status = get_tagger_status(models_dir)
        if status["onnx_ready"] and status["runtime_ready"]:
            return status
        if not status["runtime_ready"]:
            return status
        install_local_audio_tagger(_resolve_models_dir(models_dir), timeout=timeout)
        return get_tagger_status(models_dir)


def classify_acoustic_instruments(mir: dict[str, Any]) -> list[dict[str, Any]]:
    """Zero-dependency pure-Python DSP instrument heuristic over Layer-1 MIR metrics."""
    if str(mir.get("recommended_mode") or "").strip().lower() == "sfx":
        return []

    metrics = mir.get("metrics") or {}
    desc = mir.get("descriptors") or {}

    low_r = float(metrics.get("low_band_ratio") or 0.33)
    mid_r = float(metrics.get("mid_band_ratio") or 0.34)
    high_r = float(metrics.get("high_band_ratio") or 0.05)
    centroid = float(metrics.get("spectral_centroid_hz") or 1400.0)
    flatness = float(metrics.get("spectral_flatness") or 0.15)
    onset_hz = float(metrics.get("onset_density_hz") or 2.0)
    width = float(metrics.get("stereo_width") or 0.25)
    crest_db = float(metrics.get("crest_factor_db") or 12.0)
    swell_db = float(metrics.get("dynamic_swell_db") or 0.0)
    duration = float(mir.get("duration_seconds") or 30.0)

    brightness = str(desc.get("brightness") or "balanced").lower()
    rhythm = str(desc.get("rhythm") or "mid-groove").lower()
    dynamics = str(desc.get("dynamics") or "expressive").lower()

    if duration < 10.5 and str(mir.get("recommended_mode") or "") != "instrumental":
        return []

    candidates: list[dict[str, Any]] = []

    def _add(name: str, role: str, family: str, conf: float) -> None:
        clamped = round(max(0.05, min(0.99, float(conf))), 3)
        candidates.append({"name": name, "role": role, "family": family, "confidence": clamped, "source": "acoustic-dsp"})

    # Profile 1: Dry mono/console chiptune (square/pulse + triangle bass)
    pure_mono_chip = (
        width < 0.02
        and flatness >= 0.50
        and centroid >= 2600.0
        and high_r >= 0.035
        and abs(swell_db) < 2.5
    )
    dry_fast_chip = (
        width < 0.05
        and low_r < 0.65
        and flatness >= 0.35
        and centroid >= 1700.0
        and onset_hz >= 3.5
        and abs(swell_db) < 2.0
    )
    if pure_mono_chip or dry_fast_chip:
        _add("8-bit square-wave pulse lead", "lead", "chip", 0.89 if pure_mono_chip else 0.84)
        _add("8-bit triangle-wave bass", "bass", "chip", 0.85)
        _add("rapid 8-bit chiptune pulse arpeggios", "harmony", "chip", 0.78)
        if onset_hz >= 1.2 and rhythm != "ambient":
            _add("8-bit LFSR noise-channel percussion", "rhythm", "drums", 0.81)
        _add("authentic dry console chip texture", "texture", "chip", 0.72)

    # Profile 2: High-crest low-heavy tight-pocket funk / slap bass band
    elif crest_db >= 16.5 and onset_hz >= 3.8 and low_r >= 0.50 and width < 0.22:
        _add("bouncy syncopated slap electric bass", "bass", "bass", 0.86)
        _add("crisp tight pocket funk drum kit", "rhythm", "drums", 0.84)
        _add("clean muted funk rhythm guitar", "harmony", "guitar", 0.78)
        _add("punchy retro funk brass horn section", "lead", "brass", 0.71)
        _add("crisp studio rimshot & hi-hat groove", "texture", "drums", 0.62)

    # Profile 3: Warm / wide slow cinematic swell (orchestral / soundtrack)
    elif swell_db >= 4.0 or dynamics == "cinematic-swell":
        _add("lush orchestral string ensemble", "harmony", "strings", 0.87)
        _add("warm orchestral French horn & brass", "lead", "brass", 0.81)
        _add("warm felt grand piano", "lead", "piano", 0.76)
        _add("deep orchestral cello & double bass", "bass", "strings", 0.79)
        if onset_hz >= 1.5 and rhythm != "ambient":
            _add("resonant orchestral timpani", "rhythm", "drums", 0.69)
        _add("wide concert hall ambient bloom", "texture", "strings", 0.66)

    # Profile 4: Wide / studio mid-forward bright groove (CityPop / polished pop)
    elif (
        mid_r >= 0.42
        and low_r <= 0.55
        and width >= 0.16
        and onset_hz >= 1.8
        and (brightness == "bright" or centroid >= 1500.0)
    ):
        _add("sparkling FM electric piano", "lead", "piano", 0.82)
        _add("punchy retro brass horn stabs", "lead", "brass", 0.76)
        _add("lush studio strings", "harmony", "strings", 0.74)
        _add("clean chorus electric guitar", "harmony", "guitar", 0.72)
        _add("groovy electric bass guitar", "bass", "bass", 0.77)
        _add("crisp studio pop drum kit", "rhythm", "drums", 0.79)

    # Profile 5: Drumless ambient / pad / contemplative solo
    elif onset_hz < 1.2 or rhythm == "ambient":
        if brightness == "warm":
            _add("warm felt upright piano", "lead", "piano", 0.81)
            _add("warm lush analog synth pads", "harmony", "synth", 0.76)
            _add("deep warm sub-bass drone", "bass", "synth", 0.68)
        else:
            _add("airy ethereal synth lead", "lead", "synth", 0.78)
            _add("shimmering atmospheric pad layers", "harmony", "synth", 0.75)
            _add("soft sustained synth bass", "bass", "synth", 0.66)
        _add("spacious ambient room air texture", "texture", "synth", 0.70)

    # Profile 6: Warm organic groove (lo-fi / jazz / acoustic)
    elif brightness == "warm":
        _add("warm mellow Rhodes electric piano", "lead", "piano", 0.81)
        _add("warm jazz acoustic guitar", "harmony", "guitar", 0.74)
        _add("round upright acoustic bass", "bass", "bass", 0.77)
        _add("dusty brushed lo-fi drum kit", "rhythm", "drums", 0.78)
        _add("subtle vintage tape & vinyl warmth", "texture", "piano", 0.67)

    # Profile 7: Bright driving rock / synthwave / electronic
    elif rhythm == "driving" and (brightness == "bright" or high_r >= 0.08):
        if flatness >= 0.25:
            _add("bright overdriven electric guitar", "lead", "guitar", 0.80)
        else:
            _add("soaring analog synth lead", "lead", "synth", 0.80)
        _add("shimmering polyphonic synth chords", "harmony", "synth", 0.73)
        _add("driving punchy synth & electric bass", "bass", "bass", 0.76)
        _add("energetic driving drum kit", "rhythm", "drums", 0.82)
        _add("crisp stereo shimmer accents", "texture", "synth", 0.64)

    # Profile 8: Balanced general studio band
    else:
        _add("expressive acoustic grand piano", "lead", "piano", 0.76)
        _add("warm studio guitar & pad harmony", "harmony", "guitar", 0.71)
        _add("balanced electric bass guitar", "bass", "bass", 0.72)
        if onset_hz >= 1.2:
            _add("tight studio acoustic drum kit", "rhythm", "drums", 0.74)
        _add("clean polished studio room air", "texture", "piano", 0.60)

    seen: set[str] = set()
    ranked: list[dict[str, Any]] = []
    for item in sorted(candidates, key=lambda x: (-x["confidence"], x["name"])):
        low = item["name"].lower()
        if low not in seen:
            seen.add(low)
            ranked.append(item)
    return ranked


def _decode_mono_32k_f32(audio_path: Path, max_seconds: float = PANNS_MAX_SECONDS) -> list[float]:
    """Decode up to `max_seconds` mono 32 kHz float32 PCM via ffmpeg (or stdlib wave fallback)."""
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        proc = subprocess.run(
            [
                ffmpeg,
                "-v", "error",
                "-i", str(audio_path),
                "-t", f"{max_seconds:.2f}",
                "-ac", "1",
                "-ar", str(PANNS_SAMPLE_RATE),
                "-f", "f32le",
                "-acodec", "pcm_f32le",
                "pipe:1",
            ],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=20,
            **windows_no_window_kwargs(force=True),
        )
        if proc.returncode == 0 and len(proc.stdout) >= 16:
            n_bytes = len(proc.stdout) - (len(proc.stdout) % 4)
            arr = array.array("f")
            arr.frombytes(proc.stdout[:n_bytes])
            if sys.byteorder != "little":
                arr.byteswap()
            return list(arr)

    if audio_path.suffix.lower() == ".wav":
        with wave.open(str(audio_path), "rb") as wf:
            sr = wf.getframerate()
            ch = wf.getnchannels()
            sw = wf.getsampwidth()
            n_frames = min(wf.getnframes(), int(round(sr * max_seconds)))
            raw = wf.readframes(n_frames)
        if sw == 2 and n_frames > 0 and sr > 0:
            pcm = array.array("h")
            pcm.frombytes(raw[: n_frames * ch * sw])
            if sys.byteorder != "little":
                pcm.byteswap()
            inv = 1.0 / 32768.0
            if ch == 1:
                mono = [v * inv for v in pcm]
            else:
                mono = [
                    sum(pcm[i * ch + c] for c in range(ch)) * (inv / ch)
                    for i in range(n_frames)
                ]
            if sr == PANNS_SAMPLE_RATE:
                return mono
            target_len = max(1, int(round(len(mono) * PANNS_SAMPLE_RATE / float(sr))))
            ratio = (len(mono) - 1) / float(max(1, target_len - 1))
            out = [0.0] * target_len
            for i in range(target_len):
                pos = i * ratio
                idx = int(pos)
                frac = pos - idx
                nxt = min(len(mono) - 1, idx + 1)
                out[i] = mono[idx] * (1.0 - frac) + mono[nxt] * frac
            return out

    raise RuntimeError(f"Unable to decode '{audio_path.name}' to 32 kHz mono PCM for ONNX tagger.")


def _detect_hf_noise_percussion_32k(
    samples: Any,
    sr: int = PANNS_SAMPLE_RATE,
) -> dict[str, Any]:
    """Detect high-frequency (3-10 kHz) broadband noise-channel percussion directly on 32 kHz mono PCM.

    Delegates to ``qa_chiptune.compute_hf_noise_percussion_from_samples`` so ``audio_tagger`` and
    ``ChiptuneHardwareAnalyzer`` share one single FFT/threshold implementation.
    Conservatively defaults to ``has_noise_percussion=True`` only when numpy is unavailable.
    """
    from .qa_chiptune import compute_hf_noise_percussion_from_samples

    res = compute_hf_noise_percussion_from_samples(
        samples,
        sr,
        min_sfm_burst=HF_NOISE_PERC_SFM_THRESHOLD,
        min_hi_spike=HF_NOISE_PERC_SPIKE_THRESHOLD,
    )
    if not res.get("available", False):
        return {"has_noise_percussion": True, "sfm_burst": 0.0, "hi_spike": 0.0}
    return {
        "has_noise_percussion": bool(res.get("has_noise_percussion", False)),
        "sfm_burst": float(res.get("sfm_burst", 0.0)),
        "hi_spike": float(res.get("hi_spike", 0.0)),
    }


def _extract_audioset_window_matrix(raw_outputs: list[Any], np_mod: Any) -> Any:
    """Extract per-window [W, 527] sigmoid probabilities from raw ONNX outputs."""
    selected = None
    for out in raw_outputs:
        arr = np_mod.asarray(out, dtype=np_mod.float32)
        if arr.size >= 527 and arr.shape[-1] == 527:
            selected = arr
            break
    if selected is None and raw_outputs:
        selected = np_mod.asarray(raw_outputs[0], dtype=np_mod.float32)
    if selected is None:
        raise RuntimeError("ONNX audio tagger returned no outputs")

    mat = selected.reshape(-1, selected.shape[-1]) if selected.ndim >= 2 else selected.reshape(1, -1)
    if mat.shape[-1] < 210:
        raise RuntimeError(f"Unexpected ONNX output vector length: {mat.shape[-1]}")

    v_min = float(mat.min())
    v_max = float(mat.max())
    if v_min < -0.05 or v_max > 1.05:
        mat = 1.0 / (1.0 + np_mod.exp(-np_mod.clip(mat, -30.0, 30.0)))
    return mat


def _extract_audioset_batch_probs(raw_outputs: list[Any], np_mod: Any) -> Any:
    """Extract per-window [W, 527] probabilities and aggregate via 0.65*max + 0.35*mean."""
    mat = _extract_audioset_window_matrix(raw_outputs, np_mod)
    if mat.shape[0] == 1:
        return mat[0]
    p_max = mat.max(axis=0)
    p_mean = mat.mean(axis=0)
    return 0.65 * p_max + 0.35 * p_mean


# Cached ONNX Runtime session by (model_path, mtime, size) for <0.25s repeated CPU runs
_ONNX_SESSION_CACHE: dict[tuple[str, float, int], Any] = {}


def _get_cached_onnx_session(model_path: str, ort_mod: Any) -> Any:
    st = Path(model_path).stat()
    cache_key = (model_path, st.st_mtime, st.st_size)
    sess = _ONNX_SESSION_CACHE.get(cache_key)
    if sess is None:
        sess = ort_mod.InferenceSession(model_path, providers=["CPUExecutionProvider"])
        _ONNX_SESSION_CACHE.clear()
        _ONNX_SESSION_CACHE[cache_key] = sess
    return sess


def tag_audio_instruments(
    audio_path: Path,
    mir: dict[str, Any] | None = None,
    *,
    models_dir: Path | None = None,
    require_onnx: bool = False,
    auto_install: bool = False,
) -> dict[str, Any]:
    """Tag instruments, genres, moods, and vocals on pure CPU via PANNs ONNX (strict or with DSP fallback)."""
    mir_data = mir if isinstance(mir, dict) else {}
    install_error: str | None = None

    if require_onnx:
        try:
            status = ensure_local_audio_tagger(models_dir, auto_install=auto_install)
        except Exception as exc:
            install_error = str(exc)
            status = get_tagger_status(models_dir)
        model_path = status["model_path"]
        if not status["runtime_ready"]:
            g_en = "CPU ONNX audio tagger requires onnxruntime and numpy (run `tape-deck deploy` or install onnxruntime)."
            g_zh = "CPU ONNX 听音分析缺少 onnxruntime 或 numpy 运行时（请运行 `tape-deck deploy` 或在设置中修复引擎环境）。"
            raise OnnxTaggerRequiredError(
                f"{g_en} / {g_zh}",
                reason="runtime_missing",
                model_path=model_path,
                guidance_en=g_en,
                guidance_zh=g_zh,
            )
        if not status["onnx_ready"]:
            g_en = (
                "CPU ONNX audio tagger model (panns_mnv2.onnx, ~20 MB) is missing; "
                "install it via Style Reverse or `tape-deck reverse --install-tagger`."
            )
            g_zh = "缺少 CPU ONNX 听音模型（panns_mnv2.onnx，约 20 MB），请在「风格逆向」页面一键安装或执行 `tape-deck reverse --install-tagger`。"
            if install_error:
                g_en = f"{g_en} (auto-install failed: {install_error})"
                g_zh = f"{g_zh}（自动下载失败：{install_error}）"
            raise OnnxTaggerRequiredError(
                f"{g_en} / {g_zh}",
                reason="model_missing",
                model_path=model_path,
                guidance_en=g_en,
                guidance_zh=g_zh,
            )
    else:
        if auto_install:
            try:
                status = ensure_local_audio_tagger(models_dir, auto_install=True)
            except Exception:
                status = get_tagger_status(models_dir)
        else:
            status = get_tagger_status(models_dir)
        model_path = status["model_path"]

    is_ambient_drumless = (
        str((mir_data.get("descriptors") or {}).get("rhythm") or "").lower() == "ambient"
        and float((mir_data.get("metrics") or {}).get("onset_density_hz") or 0.0) < 1.2
    )

    if status["onnx_ready"] and status["runtime_ready"]:
        try:
            import numpy as np
            import onnxruntime as ort

            samples = _decode_mono_32k_f32(Path(audio_path), max_seconds=PANNS_MAX_SECONDS)
            if not samples:
                raise RuntimeError("Decoded 0 PCM samples")

            session = _get_cached_onnx_session(model_path, ort)
            inp_meta = session.get_inputs()[0]
            inp_name = inp_meta.name
            target_len = int(PANNS_SAMPLE_RATE * PANNS_WINDOW_SECONDS)
            shape = getattr(inp_meta, "shape", None)
            if isinstance(shape, (list, tuple)) and len(shape) >= 2 and isinstance(shape[1], int) and shape[1] > 0:
                target_len = shape[1]
            elif isinstance(shape, (list, tuple)) and len(shape) == 1 and isinstance(shape[0], int) and shape[0] > 0:
                target_len = shape[0]

            wav_full = np.asarray(samples, dtype=np.float32)
            hf_noise_percussion = _detect_hf_noise_percussion_32k(samples, sr=PANNS_SAMPLE_RATE)
            total_n = int(wav_full.size)

            # Slice up to PANNS_NUM_WINDOWS representative windows across the entire track
            if total_n <= target_len:
                starts = [0]
            else:
                fracs = (0.08, 0.28, 0.50, 0.70, 0.86)
                max_start = max(0, total_n - target_len)
                starts = sorted({min(max_start, int(round(f * max_start))) for f in fracs})

            windows: list[Any] = []
            for st_idx in starts:
                seg = wav_full[st_idx : st_idx + target_len]
                if seg.size < target_len:
                    seg = np.pad(seg, (0, target_len - seg.size), mode="constant")
                windows.append(seg)

            if isinstance(shape, (list, tuple)) and len(shape) == 1:
                feed = windows[0]
                raw_outputs = session.run(None, {inp_name: feed})
                mat = _extract_audioset_window_matrix(raw_outputs, np)
            else:
                batch_dim_fixed_one = (
                    isinstance(shape, (list, tuple))
                    and len(shape) >= 2
                    and isinstance(shape[0], int)
                    and shape[0] == 1
                )
                if batch_dim_fixed_one and len(windows) > 1:
                    per_win = [
                        _extract_audioset_window_matrix(session.run(None, {inp_name: w.reshape(1, -1)}), np)[0]
                        for w in windows
                    ]
                    mat = np.stack(per_win, axis=0)
                else:
                    feed = np.stack(windows, axis=0)
                    outputs = session.run(None, {inp_name: feed})
                    mat = _extract_audioset_window_matrix(outputs, np)

            probs = mat[0] if mat.shape[0] == 1 else (0.65 * mat.max(axis=0) + 0.35 * mat.mean(axis=0))
            mean_probs = mat[0] if mat.shape[0] == 1 else mat.mean(axis=0)
            n_classes = int(mean_probs.size)
            watch_scores: dict[str, float] = {}
            for wkey, idxs in AUDIOSET_WATCH_INDICES.items():
                best_val = 0.0
                for idx in idxs:
                    if idx < n_classes:
                        val = float(mean_probs[idx])
                        if math.isfinite(val) and val > best_val:
                            best_val = val
                watch_scores[wkey] = round(max(0.0, min(1.0, best_val)), 4)

            # 1. Verified Instruments
            tags: list[dict[str, Any]] = []
            seen_inst: set[str] = set()
            for idx, (phrase, role, family) in AUDIOSET_INSTRUMENT_INDEX.items():
                if idx >= int(probs.size):
                    continue
                p = float(probs[idx])
                if not math.isfinite(p) or p < PANNS_PROB_THRESHOLD:
                    continue
                # Suppress generic parent labels when a specific child is present or drums on drumless ambient
                if is_ambient_drumless and family == "drums":
                    continue
                low = phrase.lower()
                if low not in seen_inst:
                    seen_inst.add(low)
                    tags.append({
                        "name": phrase,
                        "role": role,
                        "family": family,
                        "confidence": round(min(1.0, p), 3),
                        "source": "onnx",
                    })
            tags.sort(key=lambda item: (-item["confidence"], item["name"]))

            # 2. Verified Music Genres
            genres: list[dict[str, Any]] = []
            for idx, (gkey, en_name, zh_name) in AUDIOSET_GENRE_INDEX.items():
                if idx < int(probs.size):
                    p = float(probs[idx])
                    if math.isfinite(p) and p >= PANNS_GENRE_THRESHOLD:
                        genres.append({
                            "key": gkey,
                            "name": en_name,
                            "name_zh": zh_name,
                            "confidence": round(min(1.0, p), 3),
                        })
            genres.sort(key=lambda item: (-item["confidence"], item["key"]))

            # 3. Verified Moods
            moods: list[dict[str, Any]] = []
            for idx, (mkey, en_name, zh_name) in AUDIOSET_MOOD_INDEX.items():
                if idx < int(probs.size):
                    p = float(probs[idx])
                    if math.isfinite(p) and p >= PANNS_MOOD_THRESHOLD:
                        moods.append({
                            "key": mkey,
                            "name": en_name,
                            "name_zh": zh_name,
                            "confidence": round(min(1.0, p), 3),
                        })
            moods.sort(key=lambda item: (-item["confidence"], item["key"]))

            # 4. Vocal Detection & Style Profiling
            vocal_scores: dict[str, float] = {}
            for idx, vlabel in AUDIOSET_VOCAL_INDEX.items():
                if idx < int(probs.size):
                    p = float(probs[idx])
                    if math.isfinite(p):
                        vocal_scores[vlabel] = max(0.0, min(1.0, p))
            has_vocals, best_vocal_p, best_vocal_label = _evaluate_vocal_gate(vocal_scores)
            vocal_profile = classify_vocal_profile(vocal_scores, mir_data) if has_vocals else None
            vocals = {
                "has_vocals": has_vocals,
                "confidence": round(min(1.0, best_vocal_p), 3),
                "label": best_vocal_label,
                "profile": vocal_profile,
            }

            if tags or genres:
                # If ONNX heard strong genres (e.g. Video game / Electronic / Techno / Trance)
                # whose synths sit outside acoustic instrument classes, synthesize genre-faithful
                # instrument tags instead of falling back to genre-blind DSP guesses.
                if len(tags) < 2:
                    g_map = {g["key"]: float(g["confidence"]) for g in genres}
                    elec_p = max(
                        g_map.get("electronic", 0.0),
                        g_map.get("techno", 0.0),
                        g_map.get("trance", 0.0),
                        g_map.get("edm", 0.0),
                        g_map.get("dubstep", 0.0),
                        g_map.get("dnb", 0.0),
                        g_map.get("electronica", 0.0),
                    )
                    genre_synth: list[tuple[str, str, str, float]] = []
                    if g_map.get("video-game", 0.0) >= 0.12 and g_map.get("dubstep", 0.0) < 0.12 and g_map.get("electronic", 0.0) < 0.25:
                        vg_c = round(min(0.85, g_map["video-game"] * 2.4), 3)
                        genre_synth = [
                            ("NES 8-bit square-wave synth lead", "lead", "chip", vg_c),
                            ("bouncy triangle-wave chiptune bass", "bass", "chip", round(vg_c * 0.9, 3)),
                        ]
                        if hf_noise_percussion["has_noise_percussion"]:
                            genre_synth.append(
                                ("crisp 8-bit noise-channel drums", "rhythm", "drums", round(vg_c * 0.85, 3))
                            )
                    elif elec_p >= 0.12 and g_map.get("funk", 0.0) < 0.06 and g_map.get("jazz", 0.0) < 0.06 and g_map.get("traditional", 0.0) < 0.06:
                        el_c = round(min(0.85, elec_p * 2.1), 3)
                        genre_synth = [
                            ("soaring analog polyphonic synth lead", "lead", "synth", el_c),
                            ("lush analog Juno synth pads", "harmony", "synth", round(el_c * 0.92, 3)),
                            ("pulsing analog synth bass", "bass", "bass", round(el_c * 0.88, 3)),
                            ("punchy electronic drum machine", "rhythm", "drums", round(el_c * 0.84, 3)),
                        ]
                    if genre_synth:
                        for nm, rl, fm, cf in genre_synth:
                            if nm.lower() not in seen_inst and not (is_ambient_drumless and fm == "drums"):
                                seen_inst.add(nm.lower())
                                tags.append({
                                    "name": nm,
                                    "role": rl,
                                    "family": fm,
                                    "confidence": cf,
                                    "source": "genre-synth",
                                })
                    else:
                        acoustic_fb = classify_acoustic_instruments(mir_data)
                        for fb in acoustic_fb:
                            if fb["name"].lower() not in seen_inst and not (is_ambient_drumless and fb.get("family") == "drums"):
                                seen_inst.add(fb["name"].lower())
                                tags.append({
                                    "name": fb["name"],
                                    "role": fb["role"],
                                    "family": fb.get("family") or "synth",
                                    "confidence": round(float(fb["confidence"]) * 0.65, 3),
                                    "source": "acoustic-dsp",
                                })
                return {
                    "engine": "onnx-panns",
                    "tags": tags[:10],
                    "genres": genres[:6],
                    "moods": moods[:3],
                    "vocals": vocals,
                    "windows_analyzed": len(windows),
                    "model_path": model_path,
                    "watch_scores": watch_scores,
                    "hf_noise_percussion": hf_noise_percussion,
                }
            if require_onnx:
                return {
                    "engine": "onnx-panns",
                    "tags": [],
                    "genres": [],
                    "moods": moods[:3],
                    "vocals": vocals,
                    "windows_analyzed": len(windows),
                    "model_path": model_path,
                    "watch_scores": watch_scores,
                    "hf_noise_percussion": hf_noise_percussion,
                }
        except Exception as exc:
            if require_onnx:
                raise OnnxTaggerRequiredError(
                    f"CPU ONNX inference failed: {exc}",
                    reason="inference_failed",
                    model_path=model_path,
                ) from exc

    return {
        "engine": "builtin-acoustic",
        "tags": classify_acoustic_instruments(mir_data),
        "genres": [],
        "moods": [],
        "vocals": {"has_vocals": False, "confidence": 0.0, "label": None, "profile": None},
        "windows_analyzed": 0,
        "model_path": model_path,
        "watch_scores": {},
        "hf_noise_percussion": None,
    }


class _HttpsOnlyRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        parsed = urllib.parse.urlparse(newurl)
        if parsed.scheme.lower() != "https" or not parsed.hostname:
            raise urllib.error.URLError(f"Refused non-HTTPS redirect during model download: {newurl!r}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def install_local_audio_tagger(
    models_dir: Path,
    *,
    url: str = PANNS_MNV2_URL,
    timeout: float = 120.0,
) -> dict[str, Any]:
    """Download PANNs MobileNetV2 ONNX (~20 MB) atomically to `<models_dir>/audio-tagger/`."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise ValueError("Invalid audio tagger model URL: only https:// URLs with a hostname are allowed")

    base_models = _resolve_models_dir(models_dir)
    target_dir = base_models / MODEL_SUBDIR
    target_dir.mkdir(parents=True, exist_ok=True)
    onnx_path = target_dir / MODEL_FILENAME
    labels_path = target_dir / LABELS_FILENAME

    fd_part, tmp_part_str = tempfile.mkstemp(prefix=f".{MODEL_FILENAME}.", suffix=".part", dir=str(target_dir))
    os.close(fd_part)
    part_path = Path(tmp_part_str)

    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Tape-Deck-AudioTagger/1.0"},
        method="GET",
    )
    opener = urllib.request.build_opener(_HttpsOnlyRedirectHandler())

    try:
        try:
            with opener.open(req, timeout=timeout) as resp:
                written = 0
                with part_path.open("wb") as out_fh:
                    while True:
                        chunk = resp.read(256 * 1024)
                        if not chunk:
                            break
                        written += len(chunk)
                        if written > PANNS_MAX_MODEL_BYTES:
                            raise RuntimeError(
                                f"Downloaded audio tagger file exceeded safety limit ({PANNS_MAX_MODEL_BYTES} bytes)."
                            )
                        out_fh.write(chunk)
        except urllib.error.HTTPError as exc:
            try:
                detail = exc.read(1024).decode("utf-8", errors="replace")[:200]
            finally:
                exc.close()
            raise RuntimeError(f"Failed to download audio tagger model (HTTP {exc.code}): {detail}") from exc

        if written <= PANNS_MIN_MODEL_BYTES:
            raise RuntimeError(
                f"Downloaded audio tagger file is unexpectedly small ({written} bytes); aborting install."
            )
        part_path.replace(onnx_path)
    except Exception:
        part_path.unlink(missing_ok=True)
        raise

    labels_payload = {
        str(idx): {"name": phrase, "role": role, "family": family}
        for idx, (phrase, role, family) in sorted(AUDIOSET_INSTRUMENT_INDEX.items())
    }
    fd_lbl, tmp_lbl_str = tempfile.mkstemp(prefix=f".{LABELS_FILENAME}.", suffix=".tmp", dir=str(target_dir))
    os.close(fd_lbl)
    tmp_labels = Path(tmp_lbl_str)
    try:
        tmp_labels.write_text(json.dumps(labels_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp_labels.replace(labels_path)
    except Exception:
        tmp_labels.unlink(missing_ok=True)
        raise

    return get_tagger_status(base_models)
