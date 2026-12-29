"""ChiptuneHardwareAnalyzer — Hardware Purity QA & LFSR Noise Percussion Forensics.

Provides domain routing (``standard_music`` / ``chiptune_hardware`` / ``film_sfx``),
hardware purity profiles (``nes-2a03-pure``, ``gameboy-dmg-pure``, ``retro-chip-hybrid``,
``acoustic-pure``, ``none``), negation-aware prompt trigger linting, high-frequency
3-10 kHz LFSR noise percussion detection, and 4-D + HF chiptune hardware evaluation.

NumPy is imported lazily inside DSP routines so importing this module and running
static profile inference / prompt linting never fails in minimal environments.
"""

from __future__ import annotations

import array
import re
import shutil
import subprocess
import wave
from pathlib import Path
from typing import Any

from .client import windows_no_window_kwargs

ANALYZER_DOMAINS: tuple[str, ...] = ("standard_music", "chiptune_hardware", "film_sfx")

FORBIDDEN_PURE_CHIP_PROMPT_TERMS: tuple[str, ...] = (
    r"\bkick\b",
    r"\bbass\s+drum\b",
    r"\bdrum\s+kit\b",
    r"\bdrum\s+fill\b",
    r"\bsnare\b",
    r"\bhi[-\s]?hats?\b",
    r"\bcymbals?\b",
    r"\bdpcm\b",
    r"\brock\b",
    r"\bguitar(?:[-\s]?style)?\b",
    r"\bmodern\s+transient\b",
    r"\breverb\b",
    r"\bstereo\s+room\b",
)

_PURE_CHIP_FORBIDDEN_ONNX_KEYS: tuple[str, ...] = (
    "guitar",
    "drum_machine",
    "drum_kit",
    "kick",
    "piano",
)

PURITY_PROFILES: dict[str, dict[str, Any]] = {
    "nes-2a03-pure": {
        "enabled": True,
        "strict_mono": True,
        "strict_fatal": True,
        "max_sub_20_75_pct": 5.0,
        "max_kick_35_95_pct": 8.0,
        "max_kick_spike": 0.170,
        "max_side_mid": 0.050,
        "min_hf_sfm_burst": 0.20,
        "min_hf_spike": 0.045,
        "forbidden_prompt_terms": FORBIDDEN_PURE_CHIP_PROMPT_TERMS,
        "forbidden_onnx_keys": _PURE_CHIP_FORBIDDEN_ONNX_KEYS,
    },
    "gameboy-dmg-pure": {
        "enabled": True,
        "strict_mono": True,
        "strict_fatal": True,
        "max_sub_20_75_pct": 6.0,
        "max_kick_35_95_pct": 10.0,
        "max_kick_spike": 0.190,
        "max_side_mid": 0.080,
        "min_hf_sfm_burst": 0.18,
        "min_hf_spike": 0.040,
        "forbidden_prompt_terms": FORBIDDEN_PURE_CHIP_PROMPT_TERMS,
        "forbidden_onnx_keys": _PURE_CHIP_FORBIDDEN_ONNX_KEYS,
    },
    "retro-chip-hybrid": {
        "enabled": True,
        "strict_mono": False,
        "strict_fatal": False,
        "max_sub_20_75_pct": 12.0,
        "max_kick_35_95_pct": 18.0,
        "max_kick_spike": 0.280,
        "max_side_mid": 0.650,
        "min_hf_sfm_burst": 0.15,
        "min_hf_spike": 0.035,
        "forbidden_prompt_terms": (),
        "forbidden_onnx_keys": ("guitar",),
    },
    "acoustic-pure": {
        "enabled": True,
        "strict_mono": False,
        "strict_fatal": False,
        "max_sub_20_75_pct": 100.0,
        "max_kick_35_95_pct": 100.0,
        "max_kick_spike": 10.0,
        "max_side_mid": 1.0,
        "min_hf_sfm_burst": 0.0,
        "min_hf_spike": 0.0,
        "forbidden_prompt_terms": (),
        "forbidden_onnx_keys": ("drum_machine", "synth"),
    },
    "none": {
        "enabled": False,
        "strict_mono": False,
        "strict_fatal": False,
        "max_sub_20_75_pct": 100.0,
        "max_kick_35_95_pct": 100.0,
        "max_kick_spike": 10.0,
        "max_side_mid": 1.0,
        "min_hf_sfm_burst": 0.0,
        "min_hf_spike": 0.0,
        "forbidden_prompt_terms": (),
        "forbidden_onnx_keys": (),
    },
}

_NEGATION_CLAUSE_RE = re.compile(
    r"\b(?:no|zero|without|avoid|free\s+of)\s+"
    r"(?:(?!\b(?:with|featuring|using|plus)\b)[^,.;:()\[\]\n]){1,80}"
    r"(?=[,.;:()\[\]\n]|\b(?:with|featuring|using|plus)\b|$)",
    re.IGNORECASE,
)

_GAMEBOY_CUE_RE = re.compile(r"\b(?:game\s*boy|gameboy|dmg|gb-dmg)\b", re.IGNORECASE)
_NES_8BIT_CUE_RE = re.compile(
    r"\b(?:nes|2a03|famicom|8[-\s]?bit|chiptune|pulse[-\s]?wave|square[-\s]?wave)\b",
    re.IGNORECASE,
)
_SNES_16BIT_CUE_RE = re.compile(r"\b(?:snes|16[-\s]?bit|super\s+famicom)\b", re.IGNORECASE)


def _try_import_numpy() -> Any | None:
    try:
        import numpy as np  # type: ignore[import-not-found]
    except ImportError:
        return None
    return np


def _collect_recipe_text(recipe: dict[str, Any]) -> str:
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
        "preset_id",
        "variant_id",
        "legacy_preset_id",
        "name",
        "title",
        "caption",
        "prompt",
        "style",
        "description",
        "instruments",
        "mixing_post",
        "tags",
    ):
        if key in recipe:
            _walk(recipe.get(key))
    return " ".join(parts)


def _is_sfx_recipe(recipe: dict[str, Any] | None) -> bool:
    if not recipe:
        return False
    cat = str(recipe.get("category") or "").strip().lower()
    ens = str(recipe.get("ensemble_id") or "").strip().lower()
    mode = str(recipe.get("creation_mode") or recipe.get("mode") or "").strip().lower()
    return (
        bool(recipe.get("is_sfx"))
        or mode == "sfx"
        or cat in ("film-sfx", "sfx-cinema-film")
        or cat.startswith("sfx-")
        or ens in ("film-sfx", "sfx-foley-rack")
        or ens.startswith("sfx-")
    )


def infer_purity_profile(recipe: dict[str, Any] | None) -> str:
    """Infer the hardware purity profile for a musician/studio recipe.

    Respects an explicit valid ``recipe['purity_profile']`` when provided.
    Otherwise infers safely from ``lock_plan_caption``, ``ensemble_id``,
    ``category``, and Game Boy / NES 2A03 cues.
    """
    if not recipe or not isinstance(recipe, dict):
        return "none"

    explicit = str(recipe.get("purity_profile") or "").strip().lower()
    if explicit in PURITY_PROFILES:
        return explicit

    if _is_sfx_recipe(recipe):
        return "none"

    category = str(recipe.get("category") or "").strip().lower()
    ensemble_id = str(recipe.get("ensemble_id") or "").strip().lower()
    lock_plan = bool(recipe.get("lock_plan_caption"))
    text = _collect_recipe_text(recipe)

    is_gameboy = bool(_GAMEBOY_CUE_RE.search(text))
    is_nes_or_8bit = ensemble_id == "nes-2a03-chip" or bool(_NES_8BIT_CUE_RE.search(text))
    is_snes_only = (ensemble_id == "snes-16bit-rpg" or bool(_SNES_16BIT_CUE_RE.search(text))) and not (
        ensemble_id == "nes-2a03-chip" or bool(_NES_8BIT_CUE_RE.search(text))
    )

    if lock_plan:
        if is_gameboy:
            return "gameboy-dmg-pure"
        if is_nes_or_8bit and not is_snes_only:
            return "nes-2a03-pure"

    if category == "game-retro" or ensemble_id == "nes-2a03-chip":
        return "retro-chip-hybrid"

    return "none"


def infer_analyzer_domain(
    recipe: dict[str, Any] | None,
    *,
    purity_profile: str | None = None,
) -> str:
    """Route a recipe to one of ``ANALYZER_DOMAINS`` (``standard_music``, ``chiptune_hardware``, ``film_sfx``)."""
    if _is_sfx_recipe(recipe):
        return "film_sfx"

    eff_profile = (
        purity_profile.strip().lower()
        if isinstance(purity_profile, str) and purity_profile.strip().lower() in PURITY_PROFILES
        else infer_purity_profile(recipe)
    )
    if eff_profile in ("nes-2a03-pure", "gameboy-dmg-pure", "retro-chip-hybrid"):
        return "chiptune_hardware"

    if recipe and isinstance(recipe, dict):
        category = str(recipe.get("category") or "").strip().lower()
        ensemble_id = str(recipe.get("ensemble_id") or "").strip().lower()
        if category == "game-retro" or ensemble_id == "nes-2a03-chip":
            return "chiptune_hardware"
        text = _collect_recipe_text(recipe)
        if _GAMEBOY_CUE_RE.search(text) or _NES_8BIT_CUE_RE.search(text):
            return "chiptune_hardware"

    return "standard_music"


def lint_purity_prompt(prompt: str, purity_profile: str = "nes-2a03-pure") -> list[str]:
    """Static Lint: catch forbidden modern triggers on strict pure-chip profiles.

    Strips explicit negation clauses (``no ...``, ``zero ...``, ``without ...``)
    before checking forbidden terms so negative guidance (e.g. ``no kick drum,
    zero reverb``) and authentic hardware percussion terms (``LFSR noise``,
    ``white-noise ticks``, ``chip percussion``) pass cleanly.
    """
    if not prompt:
        return []
    profile = PURITY_PROFILES.get(str(purity_profile or "").strip().lower())
    if not profile:
        return []
    terms: tuple[str, ...] = profile.get("forbidden_prompt_terms") or ()
    if not terms:
        return []

    cleaned = _NEGATION_CLAUSE_RE.sub(" ", prompt.lower())
    hits: list[str] = []
    for pat in terms:
        m = re.search(pat, cleaned, flags=re.IGNORECASE)
        if m:
            hits.append(m.group(0).strip())
    return sorted(set(hits))


def compute_hf_noise_percussion_from_samples(
    mono_samples: Any,
    sr: int,
    *,
    min_sfm_burst: float = 0.20,
    min_hi_spike: float = 0.045,
) -> dict[str, Any]:
    """Compute 3-10 kHz LFSR noise-percussion metrics directly from mono PCM samples.

    Designed so ``audio_tagger.py`` can call this directly on already-decoded
    32 kHz mono samples with zero additional ``ffmpeg`` invocations.
    """
    fallback = {
        "available": False,
        "sfm_burst": 0.0,
        "hi_spike": 0.0,
        "hi_3k_10k_pct": 0.0,
        "has_noise_percussion": False,
    }
    np = _try_import_numpy()
    if np is None or sr <= 0:
        return fallback

    try:
        mono = np.asarray(mono_samples, dtype=np.float32).ravel()
        if mono.size == 0:
            return fallback

        n_fft = 2048
        hop = 512
        if mono.size < n_fft:
            mono = np.pad(mono, (0, n_fft - mono.size))
        n_frames = max(1, (mono.size - n_fft) // hop + 1)
        win = np.hanning(n_fft).astype(np.float32)
        frames = (
            np.lib.stride_tricks.as_strided(
                mono,
                shape=(n_frames, n_fft),
                strides=(mono.strides[0] * hop, mono.strides[0]),
            )
            * win
        )
        power = np.abs(np.fft.rfft(frames, axis=1)) ** 2
        freqs = np.fft.rfftfreq(n_fft, 1.0 / float(sr))

        f_hi = min(10000.0, float(sr) * 0.495)
        m_hi = (freqs >= 3000.0) & (freqs <= f_hi)
        if not np.any(m_hi):
            return fallback

        total_pow = float(power.sum() + 1e-12)
        hi_power = power[:, m_hi]
        hi_frame_sum = hi_power.sum(axis=1)
        hi_3k_10k_pct = round(float(hi_frame_sum.sum() / total_pow * 100.0), 2)

        # Top-15% high-band burst frames -> Wiener spectral flatness (geometric / arithmetic mean)
        burst_thresh = float(np.percentile(hi_frame_sum, 85))
        burst_mask = hi_frame_sum >= burst_thresh
        burst_power = hi_power[burst_mask] if np.any(burst_mask) else hi_power
        safe_p = np.maximum(burst_power.astype(np.float64), 1e-12)
        gm = np.exp(np.mean(np.log(safe_p), axis=1))
        am = np.mean(safe_p, axis=1) + 1e-12
        sfm_burst = round(float(np.mean(gm / am)), 4)

        # 3-10 kHz 95th-percentile positive flux normalized by mean total frame RMS
        hi_env = np.sqrt(hi_frame_sum)
        tot_rms = float(np.sqrt(power.sum(axis=1)).mean() + 1e-9)
        if hi_env.size > 1:
            hi_diff = np.maximum(0.0, np.diff(hi_env))
            hi_spike = round(float(np.percentile(hi_diff, 95) / tot_rms), 4)
        else:
            hi_spike = 0.0

        has_noise = bool(sfm_burst >= min_sfm_burst and hi_spike >= min_hi_spike)
        return {
            "available": True,
            "sfm_burst": sfm_burst,
            "hi_spike": hi_spike,
            "hi_3k_10k_pct": hi_3k_10k_pct,
            "has_noise_percussion": has_noise,
        }
    except Exception:
        return fallback


def _decode_stereo_f32(
    np: Any,
    audio_path: Path,
    *,
    sr: int = 22050,
    max_seconds: float = 55.0,
) -> tuple[Any, int] | None:
    """Decode audio to stereo float32 via ffmpeg (22050 Hz), with WAV stdlib fallback."""
    if not audio_path.is_file():
        return None

    ffmpeg_bin = shutil.which("ffmpeg")
    if ffmpeg_bin:
        cmd = [
            ffmpeg_bin,
            "-v",
            "error",
            "-i",
            str(audio_path),
            "-t",
            str(max_seconds),
            "-ac",
            "2",
            "-ar",
            str(sr),
            "-f",
            "f32le",
            "pipe:1",
        ]
        try:
            proc = subprocess.run(
                cmd,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=30,
                **windows_no_window_kwargs(force=True),
            )
            if proc.returncode == 0 and len(proc.stdout) >= 8:
                n_bytes = len(proc.stdout) - (len(proc.stdout) % 8)
                arr = np.frombuffer(proc.stdout[:n_bytes], dtype=np.float32).reshape(-1, 2)
                if arr.shape[0] > 0:
                    return arr, sr
        except Exception:
            pass

    # Graceful stdlib WAV fallback if ffmpeg is absent
    if audio_path.suffix.lower() == ".wav":
        try:
            with wave.open(str(audio_path), "rb") as wf:
                if wf.getsampwidth() != 2:
                    return None
                wav_sr = wf.getframerate()
                wav_ch = wf.getnchannels()
                if wav_sr <= 0 or wav_ch <= 0:
                    return None
                max_frames = int(wav_sr * max_seconds)
                raw = wf.readframes(min(wf.getnframes(), max_frames))
                if not raw:
                    return None
                pcm = array.array("h")
                pcm.frombytes(raw[: len(raw) - (len(raw) % (2 * wav_ch))])
                data = np.asarray(pcm, dtype=np.float32) / 32768.0
                if wav_ch == 1:
                    stereo = np.stack([data, data], axis=1)
                else:
                    stereo = data.reshape(-1, wav_ch)[:, :2]
                if stereo.shape[0] > 0:
                    return stereo, wav_sr
        except Exception:
            return None

    return None


def extract_chiptune_dsp_metrics(
    audio_path: Path | str,
    *,
    max_seconds: float = 55.0,
) -> dict[str, Any] | None:
    """Extract hardware purity & LFSR percussion DSP forensics from an audio file.

    Returns ``None`` gracefully when ``numpy`` or ``ffmpeg`` (for non-WAV files)
    is unavailable or the file cannot be decoded.
    """
    np = _try_import_numpy()
    if np is None:
        return None

    path = Path(audio_path)
    decoded = _decode_stereo_f32(np, path, sr=22050, max_seconds=max_seconds)
    if decoded is None:
        return None

    st, sr = decoded
    try:
        left = st[:, 0]
        right = st[:, 1]
        mono = 0.5 * (left + right)
        side = 0.5 * (left - right)
        side_ratio = float(np.sqrt(np.mean(side**2)) / (np.sqrt(np.mean(mono**2)) + 1e-9))

        n_fft = 2048
        hop = 512
        if mono.size < n_fft:
            mono = np.pad(mono, (0, n_fft - mono.size))
        n_frames = max(1, (mono.size - n_fft) // hop + 1)
        win = np.hanning(n_fft).astype(np.float32)
        frames = (
            np.lib.stride_tricks.as_strided(
                mono,
                shape=(n_frames, n_fft),
                strides=(mono.strides[0] * hop, mono.strides[0]),
            )
            * win
        )
        power = np.abs(np.fft.rfft(frames, axis=1)) ** 2
        freqs = np.fft.rfftfreq(n_fft, 1.0 / float(sr))
        total_pow = float(power.sum() + 1e-12)

        def band_pct(f_lo: float, f_hi: float) -> float:
            mask = (freqs >= f_lo) & (freqs < f_hi)
            if not np.any(mask):
                return 0.0
            return round(float(power[:, mask].sum() / total_pow * 100.0), 2)

        sub_20_75 = band_pct(20.0, 75.0)
        kick_35_95 = band_pct(35.0, 95.0)
        bass_95_250 = band_pct(95.0, 250.0)
        mid_250_2k = band_pct(250.0, 2000.0)
        hi_2k_8k = band_pct(2000.0, 8000.0)
        air_8k = band_pct(8000.0, min(11025.0, float(sr) * 0.5 + 1.0))

        m_kick = (freqs >= 35.0) & (freqs < 95.0)
        kick_env = np.sqrt(power[:, m_kick].sum(axis=1))
        tot_rms = float(np.sqrt(power.sum(axis=1)).mean() + 1e-9)
        kick_crest = round(float(np.percentile(kick_env, 95) / (np.median(kick_env) + 1e-9)), 2)
        if kick_env.size > 1:
            kick_diff = np.maximum(0.0, np.diff(kick_env))
            kick_spike = round(float(np.percentile(kick_diff, 95) / tot_rms), 3)
        else:
            kick_spike = 0.0

        hf = compute_hf_noise_percussion_from_samples(mono, sr)

        return {
            "side_ratio": round(side_ratio, 4),
            "sub_20_75_pct": sub_20_75,
            "kick_35_95_pct": kick_35_95,
            "bass_95_250_pct": bass_95_250,
            "mid_250_2k_pct": mid_250_2k,
            "hi_2k_8k_pct": hi_2k_8k,
            "air_8k_pct": air_8k,
            "kick_crest": kick_crest,
            "kick_spike": kick_spike,
            "hf_sfm_burst": hf["sfm_burst"],
            "hf_hi_spike": hf["hi_spike"],
            "hf_3k_10k_pct": hf["hi_3k_10k_pct"],
            "has_hf_noise_percussion": hf["has_noise_percussion"],
        }
    except Exception:
        return None


def _grade_from_score(total: float) -> str:
    if total >= 90.0:
        return "S"
    if total >= 80.0:
        return "A"
    if total >= 70.0:
        return "B"
    if total >= 60.0:
        return "C"
    return "F"


def evaluate_chiptune_hardware(
    audio_path: Path | str,
    *,
    prompt: str = "",
    purity_profile: str = "nes-2a03-pure",
    expect_percussion: bool = True,
    onnx_watch: dict[str, float] | None = None,
    dsp_metrics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate an audio track under ``ChiptuneHardwareAnalyzer`` (4-D + HF percussion).

    Computes:
    - 4-D 100-point rubric (``sub_kick_energy_30``, ``kick_transient_30``,
      ``mono_purity_20``, ``onnx_prompt_purity_20``).
    - 5th check (``hf_noise_percussion``): advisory WARNING only (never fatal) when
      ``expect_percussion=True`` and 3-10 kHz LFSR noise percussion is absent.
    - ``severity``: ``"fatal"`` ONLY on strict pure profiles (``nes-2a03-pure``,
      ``gameboy-dmg-pure``) when hard DSP/ONNX limits are breached; ``"warning"``
      for mild deviations, ``retro-chip-hybrid``, or missing LFSR percussion;
      ``"ok"`` when clean.
    """
    profile_key = str(purity_profile or "none").strip().lower()
    if profile_key not in PURITY_PROFILES:
        profile_key = "nes-2a03-pure"
    profile = PURITY_PROFILES[profile_key]

    if not profile.get("enabled", True):
        return {
            "domain": "standard_music",
            "profile": "none",
            "purity_profile": "none",
            "enabled": False,
            "dsp_available": False,
            "total_score": 100.0,
            "grade": "S",
            "passed": True,
            "severity": "ok",
            "breakdown": {
                "sub_kick_energy_30": 30.0,
                "kick_transient_30": 30.0,
                "mono_purity_20": 20.0,
                "onnx_prompt_purity_20": 20.0,
            },
            "hf_noise_percussion": {
                "expected": False,
                "detected": False,
                "sfm_burst": 0.0,
                "hi_spike": 0.0,
                "hi_3k_10k_pct": 0.0,
            },
            "metrics": None,
            "onnx_watch": dict(onnx_watch or {}),
            "prompt_forbidden_hits": [],
            "fatal_issues": [],
            "warnings": [],
            "issues": [],
            "remediations": [],
        }

    prompt_hits = lint_purity_prompt(prompt, profile_key)
    ws: dict[str, float] = {k: round(float(v), 4) for k, v in (onnx_watch or {}).items()}
    metrics = dsp_metrics if dsp_metrics is not None else extract_chiptune_dsp_metrics(Path(audio_path))

    strict_mono = bool(profile["strict_mono"])
    strict_fatal = bool(profile["strict_fatal"])
    max_sub = float(profile["max_sub_20_75_pct"])
    max_kick = float(profile["max_kick_35_95_pct"])
    max_spike = float(profile["max_kick_spike"])
    max_side = float(profile["max_side_mid"])
    min_hf_sfm = float(profile["min_hf_sfm_burst"])
    min_hf_spike = float(profile["min_hf_spike"])
    forbidden_onnx: tuple[str, ...] = profile.get("forbidden_onnx_keys") or ()

    fatal_issues: list[str] = []
    warnings: list[str] = []
    remediations: list[dict[str, str]] = []

    if metrics is None:
        # Graceful fallback when numpy/ffmpeg unavailable — still evaluate ONNX + prompt lint
        d1, d2, d3 = 30.0, 30.0, 20.0
        d4 = 20.0
        warnings.append("Chiptune DSP forensics skipped (numpy/ffmpeg unavailable or unreadable audio).")
        guitar_p = ws.get("guitar", 0.0)
        if "guitar" in forbidden_onnx and guitar_p >= 0.03 and strict_fatal:
            d4 -= min(10.0, guitar_p * 300.0)
            fatal_issues.append(f"ONNX 检测到严重现代吉他渗入 (prob={guitar_p:.3f})")
        elif "guitar" in forbidden_onnx and guitar_p >= 0.015:
            d4 -= min(10.0, guitar_p * 300.0)
            warnings.append(f"ONNX 检测到现代吉他音色渗入 (prob={guitar_p:.3f})")
        if prompt_hits:
            d4 -= min(6.0, len(prompt_hits) * 1.5)
            warnings.append(f"Prompt 含现代鼓/摇滚触发词: {', '.join(prompt_hits[:6])}")
            remediations.append(
                {
                    "id": "strip_modern_prompt_terms",
                    "action": "clean_purity_prompt",
                    "severity": "warning",
                    "label_en": "Remove modern drum/rock/reverb triggers from prompt",
                    "label_zh": "清除 Prompt 中的现代鼓/摇滚/混响触发词",
                }
            )
        d4 = round(max(0.0, d4), 1)
        total = round(d1 + d2 + d3 + d4, 1)
        severity = "fatal" if fatal_issues else "warning"
        if severity == "fatal":
            remediations.insert(
                0,
                {
                    "id": "switch_nes_2a03_synth",
                    "action": "render_nes_2a03",
                    "severity": "fatal",
                    "label_en": "Render with True 5-ch NES 2A03 Hardware Synth",
                    "label_zh": "切换真 5 通道 NES 2A03 硬件波形渲染",
                },
            )
        return {
            "domain": "chiptune_hardware",
            "profile": profile_key,
            "purity_profile": profile_key,
            "enabled": True,
            "dsp_available": False,
            "total_score": total,
            "grade": _grade_from_score(total),
            "passed": severity != "fatal",
            "severity": severity,
            "breakdown": {
                "sub_kick_energy_30": d1,
                "kick_transient_30": d2,
                "mono_purity_20": d3,
                "onnx_prompt_purity_20": d4,
            },
            "hf_noise_percussion": {
                "expected": expect_percussion,
                "detected": False,
                "sfm_burst": 0.0,
                "hi_spike": 0.0,
                "hi_3k_10k_pct": 0.0,
            },
            "metrics": None,
            "onnx_watch": ws,
            "prompt_forbidden_hits": prompt_hits,
            "fatal_issues": fatal_issues,
            "warnings": warnings,
            "issues": [*fatal_issues, *warnings],
            "remediations": remediations,
        }

    sub_20_75 = float(metrics.get("sub_20_75_pct", 0.0))
    kick_35_95 = float(metrics.get("kick_35_95_pct", 0.0))
    kick_spike = float(metrics.get("kick_spike", 0.0))
    side_ratio = float(metrics.get("side_ratio", 0.0))
    hf_sfm_burst = float(metrics.get("hf_sfm_burst", 0.0))
    hf_hi_spike = float(metrics.get("hf_hi_spike", 0.0))
    hf_3k_10k_pct = float(metrics.get("hf_3k_10k_pct", 0.0))
    has_hf = bool(hf_sfm_burst >= min_hf_sfm and hf_hi_spike >= min_hf_spike)

    # Dim 1 (30 pts): Sub-Kick Energy Gate
    d1 = 30.0
    if sub_20_75 > max_sub:
        d1 -= min(15.0, (sub_20_75 - max_sub) * 1.6)
        msg = f"超低频底鼓能量偏高: 20-75Hz={sub_20_75:.1f}% (门禁 <={max_sub:.1f}%)"
        (fatal_issues if strict_fatal else warnings).append(msg)
    if kick_35_95 > max_kick:
        d1 -= min(15.0, (kick_35_95 - max_kick) * 1.2)
        msg = f"35-95Hz 现代低音鼓能量过重: {kick_35_95:.1f}% (门禁 <={max_kick:.1f}%)"
        (fatal_issues if strict_fatal else warnings).append(msg)
    d1 = round(max(0.0, d1), 1)

    # Dim 2 (30 pts): Low-Frequency Kick Transient Spike
    d2 = 30.0
    if kick_spike > max_spike:
        d2 -= min(30.0, (kick_spike - max_spike) * 125.0)
        msg = f"检测到低频底鼓瞬态冲击: kick_spike={kick_spike:.3f} (门禁 <={max_spike:.3f})"
        (fatal_issues if strict_fatal else warnings).append(msg)
    d2 = round(max(0.0, d2), 1)

    # Dim 3 (20 pts): Hardware Mono Purity
    d3 = 20.0
    if strict_mono and side_ratio > max_side:
        d3 -= min(20.0, (side_ratio - max_side) * 90.0)
        msg = f"存在非硬件立体声宽化/混响: side/mid={side_ratio:.3f} (门禁 <={max_side:.3f})"
        (fatal_issues if strict_fatal else warnings).append(msg)
    d3 = round(max(0.0, d3), 1)

    # Dim 4 (20 pts): ONNX Non-Chip Contamination + Static Prompt Trigger Lint
    d4 = 20.0
    guitar_p = ws.get("guitar", 0.0)
    drum_mach_p = ws.get("drum_machine", 0.0)
    drum_kit_p = ws.get("drum_kit", 0.0)
    kick_p = ws.get("kick", 0.0)
    piano_p = ws.get("piano", 0.0)
    synth_p = ws.get("synth", 0.0)

    if "guitar" in forbidden_onnx:
        if strict_fatal and guitar_p >= 0.03:
            d4 -= min(10.0, guitar_p * 300.0)
            fatal_issues.append(f"ONNX 检测到严重现代吉他音色渗入 (prob={guitar_p:.3f})")
        elif profile_key == "retro-chip-hybrid" and guitar_p >= 0.06:
            d4 -= min(10.0, guitar_p * 150.0)
            warnings.append(f"ONNX 检测到电吉他音色主导偏重 (prob={guitar_p:.3f})")
        elif strict_fatal and guitar_p >= 0.015:
            d4 -= min(10.0, guitar_p * 300.0)
            warnings.append(f"ONNX 检测到轻度现代吉他音色渗入 (prob={guitar_p:.3f})")

    if "drum_machine" in forbidden_onnx:
        if profile_key == "acoustic-pure":
            if drum_mach_p >= 0.05:
                d4 -= min(10.0, drum_mach_p * 120.0)
                warnings.append(f"ONNX 检测到电子鼓机渗入纯原声编配 (prob={drum_mach_p:.3f})")
        elif drum_mach_p >= 0.035 and (kick_35_95 > max_kick or kick_spike > max_spike):
            d4 -= min(8.0, drum_mach_p * 120.0)
            warnings.append(f"ONNX 检测到电子鼓机特征且伴随低频底鼓冲击 (prob={drum_mach_p:.3f})")

    if "drum_kit" in forbidden_onnx and drum_kit_p >= 0.04 and (kick_35_95 > max_kick or kick_spike > max_spike):
        d4 -= min(6.0, drum_kit_p * 100.0)
        warnings.append(f"ONNX 检测到原声套鼓特征且伴随低频底鼓冲击 (prob={drum_kit_p:.3f})")

    if "kick" in forbidden_onnx and kick_p >= 0.02 and (kick_35_95 > max_kick or kick_spike > max_spike):
        d4 -= min(8.0, kick_p * 120.0)
        warnings.append(f"ONNX 检测到现代底鼓 + 低频瞬态双重命中 (kick_prob={kick_p:.3f})")

    if "piano" in forbidden_onnx and piano_p >= 0.08:
        d4 -= min(6.0, piano_p * 60.0)
        warnings.append(f"ONNX 检测到现代钢琴键盘音色渗入 (prob={piano_p:.3f})")

    if "synth" in forbidden_onnx and profile_key == "acoustic-pure" and synth_p >= 0.08:
        d4 -= min(10.0, synth_p * 90.0)
        warnings.append(f"ONNX 检测到电子合成器渗入纯原声编配 (prob={synth_p:.3f})")

    if prompt_hits:
        d4 -= min(6.0, len(prompt_hits) * 1.5)
        warnings.append(f"Prompt 含现代鼓/摇滚触发词: {', '.join(prompt_hits[:6])}")

    d4 = round(max(0.0, d4), 1)

    # 5th check: HF 3-10 kHz LFSR noise percussion (advisory WARNING only — NEVER fatal)
    check_hf = expect_percussion and profile_key in ("nes-2a03-pure", "gameboy-dmg-pure", "retro-chip-hybrid")
    if check_hf and not has_hf:
        warnings.append(
            f"未检测到 3-10kHz LFSR 噪声军鼓/踩镲打击乐 "
            f"(sfm_burst={hf_sfm_burst:.3f} < {min_hf_sfm:.2f} 或 hi_spike={hf_hi_spike:.3f} < {min_hf_spike:.3f})"
        )

    total = round(d1 + d2 + d3 + d4, 1)
    grade = _grade_from_score(total)

    if fatal_issues:
        severity = "fatal"
    elif warnings or total < 85.0:
        severity = "warning"
    else:
        severity = "ok"

    passed = (not fatal_issues) and (not strict_fatal or total >= 85.0)

    # Structured remediations
    if severity == "fatal" and profile_key in ("nes-2a03-pure", "gameboy-dmg-pure"):
        remediations.append(
            {
                "id": "switch_nes_2a03_synth",
                "action": "render_nes_2a03",
                "severity": "fatal",
                "label_en": "Render with True 5-ch NES 2A03 Hardware Synth",
                "label_zh": "切换真 5 通道 NES 2A03 硬件波形渲染",
            }
        )
    elif check_hf and not has_hf and profile_key in ("nes-2a03-pure", "gameboy-dmg-pure", "retro-chip-hybrid"):
        remediations.append(
            {
                "id": "enable_lfsr_noise_percussion",
                "action": "render_nes_2a03",
                "severity": "warning",
                "label_en": "Render with NES 2A03 Hardware Synth (LFSR + DPCM drums)",
                "label_zh": "使用真 5 通道 NES 2A03 硬件合成器补齐 LFSR 噪声打击乐",
            }
        )

    if prompt_hits:
        remediations.append(
            {
                "id": "strip_modern_prompt_terms",
                "action": "clean_purity_prompt",
                "severity": "warning",
                "label_en": "Remove modern drum/rock/reverb triggers from prompt",
                "label_zh": "清除 Prompt 中的现代鼓/摇滚/混响触发词",
            }
        )

    return {
        "domain": "chiptune_hardware" if profile_key != "acoustic-pure" else "standard_music",
        "profile": profile_key,
        "purity_profile": profile_key,
        "enabled": True,
        "dsp_available": True,
        "total_score": total,
        "grade": grade,
        "passed": passed,
        "severity": severity,
        "breakdown": {
            "sub_kick_energy_30": d1,
            "kick_transient_30": d2,
            "mono_purity_20": d3,
            "onnx_prompt_purity_20": d4,
        },
        "hf_noise_percussion": {
            "expected": expect_percussion,
            "detected": has_hf,
            "sfm_burst": hf_sfm_burst,
            "hi_spike": hf_hi_spike,
            "hi_3k_10k_pct": hf_3k_10k_pct,
        },
        "metrics": metrics,
        "onnx_watch": ws,
        "prompt_forbidden_hits": prompt_hits,
        "fatal_issues": fatal_issues,
        "warnings": warnings,
        "issues": [*fatal_issues, *warnings],
        "remediations": remediations,
    }


__all__ = [
    "ANALYZER_DOMAINS",
    "FORBIDDEN_PURE_CHIP_PROMPT_TERMS",
    "PURITY_PROFILES",
    "compute_hf_noise_percussion_from_samples",
    "evaluate_chiptune_hardware",
    "extract_chiptune_dsp_metrics",
    "infer_analyzer_domain",
    "infer_purity_profile",
    "lint_purity_prompt",
]
