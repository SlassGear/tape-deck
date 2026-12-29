"""V8.6 Chiptune Hardware Purity QA, ABC Anti-Monotony, LFSR De-hallucination,
Two-Tier Severity, NES 2A03 5-Channel Hardware Synth, CLI `nes-render`, and
Worker RPC `track.renderNesHardware` comprehensive test suite.
"""

from __future__ import annotations

import array
import io
import json
import math
import os
import random
import shutil
import sys
import tempfile
import types
import unittest
import wave
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from typing import Any
from unittest import mock

from tape_deck.audio_tagger import (
    AUDIOSET_WATCH_INDICES,
    HF_NOISE_PERC_SFM_THRESHOLD,
    HF_NOISE_PERC_SPIKE_THRESHOLD,
    PANNS_SAMPLE_RATE,
    _detect_hf_noise_percussion_32k,
    tag_audio_instruments,
)
from tape_deck.cli import main as cli_main
from tape_deck.client import AceMusicError
from tape_deck.musician import (
    PRESET_BY_ID,
    compile_musician_recipe,
    resolve_preset_by_id,
    resolve_preset_variant,
)
from tape_deck.nes_synth import (
    NES_DRUM_MODES,
    NES_SAMPLE_RATE,
    _infer_style_hint,
    parse_abc_score,
    render_abc_to_nes_2a03,
)
from tape_deck.qa import (
    analyze_abc_melody_health,
    evaluate_track,
    evaluate_track_record_qa,
)
from tape_deck.qa_chiptune import (
    ANALYZER_DOMAINS,
    PURITY_PROFILES,
    compute_hf_noise_percussion_from_samples,
    evaluate_chiptune_hardware,
    extract_chiptune_dsp_metrics,
    infer_analyzer_domain,
    infer_purity_profile,
    lint_purity_prompt,
)
from tape_deck.qa_gate import lint_prompt_and_recipe, run_static_hard_gate
from tape_deck.worker import StudioWorker

ROOT = Path(__file__).resolve().parents[1]

try:
    import numpy as _REAL_NP  # type: ignore[import-not-found]

    HAS_NUMPY = True
except ImportError:
    _REAL_NP = None
    HAS_NUMPY = False


# ---------------------------------------------------------------------------
# Pure-stdlib WAV synthesis helpers (work in minimal sandbox without numpy)
# ---------------------------------------------------------------------------
def _write_mono_wav(path: Path, sr: int, samples: list[float]) -> Path:
    pcm = array.array("h", [0] * len(samples))
    for i, s in enumerate(samples):
        v = max(-1.0, min(1.0, s))
        pcm[i] = int(round(v * 28000.0))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return path


def _make_dry_mono_nes_wav(
    dest: Path,
    *,
    duration: float = 16.0,
    sr: int = 44100,
    bpm: float = 156.0,
) -> Path:
    """Synthesize a clean 44.1 kHz 1-ch dry mono D-minor/Dorian NES-like WAV."""
    n = int(round(sr * duration))
    beat_period = 60.0 / bpm
    two_pi = 2.0 * math.pi
    melody_freqs = (587.33, 659.25, 698.46, 880.0, 987.77, 1046.5, 880.0, 698.46)
    out = [0.0] * n
    for i in range(n):
        t = i / sr
        beat_idx = int(t / beat_period)
        phase = t % beat_period
        env = min(1.0, phase / 0.006) * (0.35 + 0.65 * math.exp(-phase * 5.2))
        f_mel = melody_freqs[beat_idx % len(melody_freqs)]
        val = (
            0.22 * math.sin(two_pi * 146.83 * t)
            + 0.30 * math.sin(two_pi * 293.66 * t)
            + 0.26 * math.sin(two_pi * 349.23 * t)
            + 0.24 * math.sin(two_pi * 440.0 * t)
            + 0.30 * math.sin(two_pi * f_mel * t)
            + 0.10 * math.sin(two_pi * 3520.0 * t)
        )
        out[i] = 0.55 * env * val
    return _write_mono_wav(dest, sr, out)


# ---------------------------------------------------------------------------
# Realistic K1-style (diverse multi-chord) & K2-style (monotony warning) ABCs
# ---------------------------------------------------------------------------
# K1-style 16-bar Stage 1 ninja theme in Dm: 5 chords (Dm/Bb/Gm/A/C), 100% unique bars, 0 dead-air
_K1_DIVERSE_ABC = """X:1
T:KAGE Stage 1 Diverse Test
M:4/4
L:1/16
Q:1/4=156
V: Vocal clef=treble name="Vocal" snm="Voc."
V: Ins clef=treble name="Ins Melody" snm="Inst."
K:Dm
V: Vocal
Z16|
V: Ins
"Dm"d2f2a2d'2 c'2a2f2e2|"Bb"d2f2b2d'2 c'2b2a2f2|"Gm"g2b2d'2g2 f2e2d2c2|"A"e2^c2A2^c2 e2a2^c'4|
"Dm"a2f2d2a2 g2f2e2d2|"C"c2e2g2c'2 b2a2g2e2|"Bb"f2d2B2d2 f2b2a2g2|"A"a2^g2a2e2 ^c2A2^c2e2|
"Dm"d'2c'2a2f2 d2f2a2d'2|"Gm"b2a2g2f2 g2b2d'2b2|"C"c'2b2g2e2 c2e2g2c'2|"Dm"a2g2f2e2 d2A2d2f2|
"Bb"b2f2d2b2 a2g2f2d2|"Gm"g2d2B2g2 f2e2d2B2|"A"e2a2^c'2e'2 d'2^c'2a2e2|"Dm"d'2-d'2a2f2 [DFa]2e2d4|
"""

# K2-style 34-bar single-chord Em monotony score:
# - 34 bars, all marked "Em" (single_chord_stasis)
# - Only 7 unique bar patterns -> 7/34 = 20.6% < 35% (low_bar_diversity)
# - 10 rest-heavy bars (z12/z16 >= 50% rest) -> 10/34 = 29.4% > 25% (excessive_rest_bars)
# - Identical 2-bar cell repeated 8 times >= 4 (copy_paste_2bar_loop)
# - Rich pitch classes (E, F, G, A, B, C, D) -> NEVER triggers collapsed=True!
_K2_MONOTONY_34BAR_ABC = """X:1
T:KAGE Boss Monotony Warning Test
M:4/4
L:1/16
Q:1/4=150
V: Ins clef=treble name="Ins Melody" snm="Inst."
K:Em
V: Ins
"Em"E2G2B2e2 d2B2G2F2|"Em"E2B2g2f2 e2d2B2G2|
"Em"E2G2B2e2 d2B2G2F2|"Em"E2B2g2f2 e2d2B2G2|
"Em"E2G2B2e2 d2B2G2F2|"Em"E2B2g2f2 e2d2B2G2|
"Em"E2G2B2e2 d2B2G2F2|"Em"E2B2g2f2 e2d2B2G2|
"Em"E2G2B2e2 d2B2G2F2|"Em"E2B2g2f2 e2d2B2G2|
"Em"E2G2B2e2 d2B2G2F2|"Em"E2B2g2f2 e2d2B2G2|
"Em"E2G2B2e2 d2B2G2F2|"Em"E2B2g2f2 e2d2B2G2|
"Em"E2G2B2e2 d2B2G2F2|"Em"E2B2g2f2 e2d2B2G2|
"Em"e4z12|"Em"B4z12|"Em"e4z12|"Em"B4z12|
"Em"e4z12|"Em"B4z12|"Em"e4z12|"Em"B4z12|
"Em"e4z12|"Em"B4z12|
"Em"g2f2e2d2 c2B2A2G2|"Em"A2B2c2d2 e2f2g2e2|
"Em"g2f2e2d2 c2B2A2G2|"Em"A2B2c2d2 e2f2g2e2|
"Em"g2f2e2d2 c2B2A2G2|"Em"A2B2c2d2 e2f2g2e2|
"Em"e2d2c2B2 A2G2F2E2|"Em"e2d2c2B2 A2G2F2E2|
"""

# Single-chord 16-bar drone/ritual score (unique bars, 0 dead-air, 0 2-bar repeats)
_SINGLE_CHORD_DIVERSE_16BAR_ABC = """X:1
T:Ritual Drone Single Chord
M:4/4
L:1/16
Q:1/4=96
V: Ins clef=treble name="Ins Melody" snm="Inst."
K:Em
V: Ins
"Em"E4G4B4e4|"Em"e4d4B4G4|"Em"E4A4B4d4|"Em"d4c4B4A4|
"Em"G4B4e4g4|"Em"g4f4e4d4|"Em"B4d4e4g4|"Em"f4e4d4B4|
"Em"E4F4G4B4|"Em"A4G4F4E4|"Em"G4A4B4d4|"Em"c4B4A4G4|
"Em"B4e4g4b4|"Em"a4g4f4e4|"Em"d4e4g4f4|"Em"e4B4G4E4|
"""

# 16-bar loop boundary test:
# - 5 unique bars / 16 = 31.25% (>= 25% loop_mode thresh, < 35% non-loop thresh)
# - 2-bar cell (A, B) repeated 4 times (< 6 loop_mode thresh, >= 4 non-loop thresh)
# - Multiple chords so single_chord_stasis does not trigger; 0 rest bars
_LOOP_THRESHOLD_16BAR_ABC = """X:1
T:Loop Boundary Test
M:4/4
L:1/16
Q:1/4=140
V: Ins clef=treble name="Ins Melody" snm="Inst."
K:Dm
V: Ins
"Dm"d2f2a2d'2 c'2a2f2e2|"Bb"d2f2b2d'2 c'2b2a2f2|
"Dm"d2f2a2d'2 c'2a2f2e2|"Bb"d2f2b2d'2 c'2b2a2f2|
"Dm"d2f2a2d'2 c'2a2f2e2|"Bb"d2f2b2d'2 c'2b2a2f2|
"Dm"d2f2a2d'2 c'2a2f2e2|"Bb"d2f2b2d'2 c'2b2a2f2|
"Gm"g2b2d'2g2 f2e2d2c2|"A"e2^c2A2^c2 e2a2^c'4|
"Gm"g2b2d'2g2 f2e2d2c2|"A"e2^c2A2^c2 e2a2^c'4|
"Gm"g2b2d'2g2 f2e2d2c2|"A"e2^c2A2^c2 e2a2^c'4|
"C"c2e2g2c'2 b2a2g2e2|"Dm"d2f2a2d'2 c'2a2f2e2|
"""

# Modal E Phrygian boss ABC for parser & synth testing
_EPHRYG_BOSS_ABC = """X:1
T:Boss E Phrygian Test
M:4/4
L:1/16
Q:1/4=150
V: Ins clef=treble name="Ins Melody" snm="Inst."
K:Ephryg
V: Ins
"Em"E2F2G2B2 e2f2e2d2|"F"c2B2A2G2 F2A2c2f2|
"G"g2f2e2d2 B2d2g2d2|"Em"e2f2e2B2 G2F2E4|
"Em"e2f2g2b2 a2g2f2e2|"C"c2e2g2c'2 b2a2g2e2|
"D"d2f2a2d'2 c'2b2a2f2|"B7"B2^d2f2b2 a2f2^d2B2|
"""


class TestV86ChiptuneQaAndNesSynth(unittest.TestCase):
    # ------------------------------------------------------------------
    # 1. Three-Domain Analyzer Routing & Purity Profiles
    # ------------------------------------------------------------------
    def test_three_domain_analyzer_routing_and_purity_profiles(self) -> None:
        self.assertEqual(ANALYZER_DOMAINS, ("standard_music", "chiptune_hardware", "film_sfx"))
        self.assertIn("nes-2a03-pure", PURITY_PROFILES)
        self.assertIn("gameboy-dmg-pure", PURITY_PROFILES)
        self.assertIn("retro-chip-hybrid", PURITY_PROFILES)

        # #70 default & @boss-phrygian -> nes-2a03-pure / chiptune_hardware
        p70_base = PRESET_BY_ID["70-kage-cyber-ninja-8bit"]
        p70_default = resolve_preset_variant(p70_base, "default")
        self.assertEqual(infer_purity_profile(p70_default), "nes-2a03-pure")
        self.assertEqual(infer_analyzer_domain(p70_default), "chiptune_hardware")

        p70_boss = resolve_preset_variant(p70_base, "boss-phrygian")
        self.assertEqual(infer_purity_profile(p70_boss), "nes-2a03-pure")
        self.assertEqual(infer_analyzer_domain(p70_boss), "chiptune_hardware")

        # #70@hd-stereo -> retro-chip-hybrid / chiptune_hardware
        p70_hd = resolve_preset_variant(p70_base, "hd-stereo")
        self.assertEqual(infer_purity_profile(p70_hd), "retro-chip-hybrid")
        self.assertEqual(infer_analyzer_domain(p70_hd), "chiptune_hardware")

        # Presets 01..04 -> retro-chip-hybrid / chiptune_hardware AND lock_plan_caption=False invariant!
        for pid in (
            "01-8bit-virtuoso",
            "02-8bit-twilight-town",
            "03-8bit-boss-battle",
            "04-16bit-snes-fantasy",
        ):
            with self.subTest(preset_id=pid):
                preset = PRESET_BY_ID[pid]
                self.assertFalse(
                    bool(preset.get("lock_plan_caption", False)),
                    f"Preset {pid} must preserve lock_plan_caption=False invariant",
                )
                self.assertEqual(infer_purity_profile(preset), "retro-chip-hybrid")
                self.assertEqual(infer_analyzer_domain(preset), "chiptune_hardware")

        # Legacy aliases 61, 62 -> nes-2a03-pure; 63 -> gameboy-dmg-pure
        for alias_id, expected_profile in (
            ("61-8bit-nes-pure-chip", "nes-2a03-pure"),
            ("62-8bit-dungeon-boss-locked", "nes-2a03-pure"),
            ("63-8bit-gameboy-chiptune-locked", "gameboy-dmg-pure"),
        ):
            with self.subTest(alias_id=alias_id):
                resolved = resolve_preset_by_id(alias_id)
                self.assertIsNotNone(resolved)
                assert resolved is not None
                self.assertTrue(bool(resolved.get("lock_plan_caption")))
                self.assertEqual(infer_purity_profile(resolved), expected_profile)
                self.assertEqual(infer_analyzer_domain(resolved), "chiptune_hardware")

        # 37-sfx-* .. 42-sfx-* presets -> film_sfx / none
        sfx_ids = [pid for pid in PRESET_BY_ID if "-sfx-" in pid]
        self.assertGreaterEqual(len(sfx_ids), 6, "Expected all 6 SFX presets (37-42) in catalog")
        for sfx_id in sfx_ids:
            with self.subTest(sfx_id=sfx_id):
                sfx_preset = PRESET_BY_ID[sfx_id]
                self.assertEqual(infer_purity_profile(sfx_preset), "none")
                self.assertEqual(infer_analyzer_domain(sfx_preset), "film_sfx")

        # Regular music presets -> standard_music / none
        for music_id in (
            "05-cyber-stealth-bgm",
            "46-guofeng-wuxia-jianghu",
            "51-nordic-viking-ritual",
        ):
            with self.subTest(music_id=music_id):
                mp = PRESET_BY_ID[music_id]
                self.assertEqual(infer_purity_profile(mp), "none")
                self.assertEqual(infer_analyzer_domain(mp), "standard_music")

        # Fallback / None safety
        self.assertEqual(infer_purity_profile(None), "none")
        self.assertEqual(infer_analyzer_domain(None), "standard_music")

    # ------------------------------------------------------------------
    # 2. Strict Pure-Chip Static Prompt Lint, Negations & 81-Recipe Gate
    # ------------------------------------------------------------------
    def test_strict_pure_chip_static_prompt_lint_and_negations(self) -> None:
        clean_base = (
            "Authentic locked dry monophonic NES 2A03 8-bit chiptune stage loop with "
            "50% pulse-wave lead, 25% square-wave arpeggios, quantized triangle-wave bass, "
            "and 15-bit LFSR noise ticks"
        )
        self.assertEqual(lint_purity_prompt(clean_base, "nes-2a03-pure"), [])
        clean_lint = lint_prompt_and_recipe(
            clean_base,
            duration=45,
            creation_mode="instrumental",
            bpm=156,
            purity_profile="nes-2a03-pure",
        )
        self.assertTrue(clean_lint["passed"])
        self.assertEqual(clean_lint["score"], 100.0)
        self.assertEqual(clean_lint["metrics"]["purity_forbidden_hits"], [])

        # Every forbidden modern trigger must fail both lint_purity_prompt and lint_prompt_and_recipe
        forbidden_samples = (
            "DPCM kick",
            "snare rolls",
            "hi-hats",
            "rock",
            "guitar-solo",
            "modern transient snap",
            "reverb",
        )
        for bad_term in forbidden_samples:
            with self.subTest(bad_term=bad_term):
                polluted = f"{clean_base}, featuring {bad_term}"
                hits = lint_purity_prompt(polluted, "nes-2a03-pure")
                self.assertTrue(hits, f"Expected lint_purity_prompt to reject {bad_term!r}")
                res = lint_prompt_and_recipe(
                    polluted,
                    duration=45,
                    creation_mode="instrumental",
                    bpm=156,
                    purity_profile="nes-2a03-pure",
                )
                self.assertFalse(res["passed"], f"Expected hard lint failure for {bad_term!r}")
                self.assertLess(res["score"], 100.0)
                self.assertTrue(res["metrics"]["purity_forbidden_hits"])
                self.assertTrue(any("forbids modern drum/rock/reverb trigger" in i for i in res["issues"]))

                # retro-chip-hybrid must allow these terms
                self.assertEqual(lint_purity_prompt(polluted, "retro-chip-hybrid"), [])

        # Explicit negations + LFSR noise ticks must pass cleanly
        negated_prompt = (
            f"{clean_base}, no kick drum, zero reverb, without snare rolls, "
            "avoid hi-hats, free of rock guitar-solo, with crisp LFSR noise ticks"
        )
        self.assertEqual(lint_purity_prompt(negated_prompt, "nes-2a03-pure"), [])
        neg_lint = lint_prompt_and_recipe(
            negated_prompt,
            duration=45,
            creation_mode="instrumental",
            bpm=156,
            purity_profile="nes-2a03-pure",
        )
        self.assertTrue(neg_lint["passed"])
        self.assertEqual(neg_lint["score"], 100.0)
        self.assertEqual(neg_lint["metrics"]["purity_forbidden_hits"], [])

        # All 81 catalog recipes must pass run_static_hard_gate(ROOT) at 100.0
        gate = run_static_hard_gate(ROOT)
        self.assertTrue(gate["passed"], f"Static hard gate failed: {gate.get('errors')}")
        self.assertEqual(gate["score"], 100.0)
        lint_check = next(c for c in gate["checks"] if c["id"] == "default_prompt_lint_pass")
        self.assertTrue(lint_check["passed"])
        self.assertEqual(lint_check["details"]["total_recipe_count"], 81)
        self.assertEqual(lint_check["details"]["min_score"], 100.0)

    # ------------------------------------------------------------------
    # 3. ABC Anti-Monotony WARNING-Only Rule & Drone / SFX / Loop Exemptions
    # ------------------------------------------------------------------
    def test_abc_anti_monotony_is_warning_only_and_exempts_drone_and_sfx(self) -> None:
        # K2-style 34-bar single-chord Em / low unique-bar / excessive dead-air / repeated 2-bar loop
        k2 = analyze_abc_melody_health(_K2_MONOTONY_34BAR_ABC, instrumental=True)
        self.assertTrue(k2["checked"])
        self.assertFalse(k2["collapsed"], "Anti-monotony must NEVER set collapsed=True")
        self.assertEqual(k2["bar_count"], 34)
        self.assertEqual(k2["unique_chords"], 1)
        self.assertGreaterEqual(k2["dominant_chord_ratio"], 0.95)
        self.assertLess(k2["unique_bar_ratio"], 0.35)
        self.assertGreater(k2["dead_air_rest_ratio"], 0.25)
        self.assertGreaterEqual(k2["max_2bar_loop_repeats"], 4)
        self.assertGreater(k2["monotony_penalty"], 0.0)
        self.assertLessEqual(k2["monotony_penalty"], 6.0)
        joined_warns = "\n".join(k2["warnings"])
        for tag in (
            "single_chord_stasis",
            "low_bar_diversity",
            "excessive_rest_bars",
            "copy_paste_2bar_loop",
        ):
            self.assertIn(tag, joined_warns, f"Missing expected warning tag {tag!r}: {k2['warnings']}")

        # Verify evaluate_track() NEVER populates fatal_issues or caps grade due to monotony warnings
        with tempfile.TemporaryDirectory(prefix="v86-abc-monotony-") as tmp:
            tmp_path = Path(tmp)
            wav = _make_dry_mono_nes_wav(tmp_path / "k2_mono.wav", duration=16.0, bpm=150.0)
            empty_models = tmp_path / "models"
            empty_models.mkdir()

            recipe = deepcopy(PRESET_BY_ID["05-cyber-stealth-bgm"])
            recipe["bpm"] = 150
            recipe["keyscale"] = "D minor"
            recipe["timesignature"] = 4
            recipe["duration"] = 16
            recipe["expected_profile"] = {
                "energy": "high",
                "percussive": True,
                "stereo_wide": False,
                "vocal": False,
            }
            compiled = compile_musician_recipe(recipe, prompt_lang="en")
            # Override stereo to 2ch check or use #70 with mocked clean DSP so audio_fidelity is 25.0
            recipe_70 = deepcopy(PRESET_BY_ID["70-kage-cyber-ninja-8bit"])
            recipe_70["bpm"] = 150
            recipe_70["duration"] = 16
            compiled_70 = compile_musician_recipe(recipe_70, prompt_lang="en")
            clean_dsp = {
                "side_ratio": 0.0,
                "sub_20_75_pct": 1.0,
                "kick_35_95_pct": 3.0,
                "bass_95_250_pct": 14.0,
                "mid_250_2k_pct": 62.0,
                "hi_2k_8k_pct": 18.0,
                "air_8k_pct": 2.0,
                "kick_crest": 2.0,
                "kick_spike": 0.06,
                "hf_sfm_burst": 0.42,
                "hf_hi_spike": 0.11,
                "hf_3k_10k_pct": 15.0,
                "has_hf_noise_percussion": True,
            }
            meta = {
                "prompt": compiled_70["prompt_en"],
                "duration_seconds": 16.0,
                "score_abc": _K2_MONOTONY_34BAR_ABC,
                "plan": {
                    "bpm": 150,
                    "keyscale": "D minor",
                    "timesignature": "4/4",
                    "duration": 16.0,
                    "language": "zxx",
                    "caption": compiled_70["prompt_en"],
                },
            }
            with mock.patch("tape_deck.qa_chiptune.extract_chiptune_dsp_metrics", return_value=clean_dsp):
                res = evaluate_track(recipe_70, wav, meta, models_dir=empty_models)
            self.assertEqual(res["fatal_issues"], [], "ABC anti-monotony must NEVER populate fatal_issues")
            self.assertTrue(res["passed"], f"Expected non-fatal monotony track to still pass: {res}")
            self.assertIn(res["grade"], ("S", "A"), f"Grade must not be capped to C: {res['grade']}")
            self.assertGreater(res["total_score"], 79.9)
            self.assertTrue(any("single_chord_stasis" in w for w in res["warnings"]))
            self.assertTrue(any(r.get("id") == "reroll_chord_anchor" for r in res["remediations"]))
            _ = compiled  # silence unused

        # K1-style multi-chord diverse ABC -> 0 warnings, 0.0 penalty
        k1 = analyze_abc_melody_health(_K1_DIVERSE_ABC, instrumental=True)
        self.assertTrue(k1["checked"])
        self.assertFalse(k1["collapsed"])
        self.assertGreaterEqual(k1["unique_chords"], 5)
        self.assertGreaterEqual(k1["unique_bar_ratio"], 0.60)
        self.assertEqual(k1["warnings"], [])
        self.assertEqual(k1["monotony_penalty"], 0.0)

        # creation_mode="sfx" -> fully exempted (0 warnings, 0 penalty)
        sfx_res = analyze_abc_melody_health(
            _K2_MONOTONY_34BAR_ABC,
            instrumental=True,
            context={"creation_mode": "sfx"},
        )
        self.assertEqual(sfx_res["warnings"], [])
        self.assertEqual(sfx_res["monotony_penalty"], 0.0)

        # ambient / drone / ritual / zen contexts -> single_chord_stasis exempted
        non_exempt = analyze_abc_melody_health(
            _SINGLE_CHORD_DIVERSE_16BAR_ABC,
            instrumental=True,
            context={"category": "game-retro", "prompt": "fast action stage"},
        )
        self.assertTrue(any("single_chord_stasis" in w for w in non_exempt["warnings"]))

        for exempt_term in ("ambient", "drone", "ritual", "zen"):
            with self.subTest(exempt_term=exempt_term):
                ex = analyze_abc_melody_health(
                    _SINGLE_CHORD_DIVERSE_16BAR_ABC,
                    instrumental=True,
                    context={"category": exempt_term, "prompt": f"meditative {exempt_term} piece"},
                )
                self.assertEqual(ex["warnings"], [])
                self.assertEqual(ex["monotony_penalty"], 0.0)

        # loop_mode=True -> relaxed diversity (25%) & 2-bar loop (6) thresholds
        non_loop = analyze_abc_melody_health(
            _LOOP_THRESHOLD_16BAR_ABC,
            instrumental=True,
            context={"loop_mode": False},
        )
        self.assertTrue(any("low_bar_diversity" in w for w in non_loop["warnings"]))
        self.assertTrue(any("copy_paste_2bar_loop" in w for w in non_loop["warnings"]))

        loop_res = analyze_abc_melody_health(
            _LOOP_THRESHOLD_16BAR_ABC,
            instrumental=True,
            context={"loop_mode": True},
        )
        self.assertEqual(loop_res["warnings"], [])
        self.assertEqual(loop_res["monotony_penalty"], 0.0)

    # ------------------------------------------------------------------
    # 4. Mono-Penalty Bug Fix & Two-Tier Severity Hard-Veto Ceiling
    # ------------------------------------------------------------------
    def test_mono_bug_fix_and_two_tier_severity_hard_veto_ceiling(self) -> None:
        with tempfile.TemporaryDirectory(prefix="v86-two-tier-") as tmp:
            tmp_path = Path(tmp)
            wav = _make_dry_mono_nes_wav(tmp_path / "pure_mono.wav", duration=16.0, bpm=156.0)
            empty_models = tmp_path / "models"
            empty_models.mkdir()

            recipe_pure = deepcopy(PRESET_BY_ID["70-kage-cyber-ninja-8bit"])
            recipe_pure["duration"] = 16
            # Explicitly set stereo_wide=True to prove evaluate_track overrides it for nes-2a03-pure!
            recipe_pure["expected_profile"]["stereo_wide"] = True
            compiled = compile_musician_recipe(recipe_pure, prompt_lang="en")
            base_meta = {
                "prompt": compiled["prompt_en"],
                "duration_seconds": 16.0,
                "score_abc": _K1_DIVERSE_ABC,
                "plan": {
                    "bpm": 156,
                    "keyscale": "D minor",
                    "timesignature": "4/4",
                    "duration": 16.0,
                    "language": "zxx",
                    "caption": compiled["prompt_en"],
                },
            }

            clean_mono_dsp = {
                "side_ratio": 0.0,
                "sub_20_75_pct": 1.2,
                "kick_35_95_pct": 3.5,
                "bass_95_250_pct": 14.0,
                "mid_250_2k_pct": 60.0,
                "hi_2k_8k_pct": 19.0,
                "air_8k_pct": 2.3,
                "kick_crest": 2.1,
                "kick_spike": 0.07,
                "hf_sfm_burst": 0.45,
                "hf_hi_spike": 0.12,
                "hf_3k_10k_pct": 16.0,
                "has_hf_noise_percussion": True,
            }

            # Case A: Dry mono NES 2A03 -> full stereo credit, S grade, passed=True, no fatal issues
            with mock.patch("tape_deck.qa_chiptune.extract_chiptune_dsp_metrics", return_value=clean_mono_dsp):
                pure_ok = evaluate_track(recipe_pure, wav, base_meta, models_dir=empty_models)
            self.assertEqual(pure_ok["analyzer_domain"], "chiptune_hardware")
            self.assertEqual(pure_ok["purity_profile"], "nes-2a03-pure")
            self.assertEqual(pure_ok["breakdown"]["audio_fidelity"], 25.0)
            self.assertEqual(pure_ok["breakdown"]["acoustic_profile"], 20.0)
            self.assertTrue(pure_ok["passed"])
            self.assertEqual(pure_ok["grade"], "S")
            self.assertEqual(pure_ok["fatal_issues"], [])
            self.assertEqual(pure_ok["diagnostics"]["hardware_purity"]["severity"], "ok")

            # Case B: Fatal modern kick + stereo bleed on nes-2a03-pure -> hard veto ceiling
            bleed_dsp = {
                "side_ratio": 0.34,
                "sub_20_75_pct": 18.5,
                "kick_35_95_pct": 27.0,
                "bass_95_250_pct": 18.0,
                "mid_250_2k_pct": 28.0,
                "hi_2k_8k_pct": 7.5,
                "air_8k_pct": 1.0,
                "kick_crest": 6.4,
                "kick_spike": 0.32,
                "hf_sfm_burst": 0.35,
                "hf_hi_spike": 0.09,
                "hf_3k_10k_pct": 8.0,
                "has_hf_noise_percussion": True,
            }
            with mock.patch("tape_deck.qa_chiptune.extract_chiptune_dsp_metrics", return_value=bleed_dsp):
                pure_fatal = evaluate_track(recipe_pure, wav, base_meta, models_dir=empty_models)
            self.assertTrue(pure_fatal["fatal_issues"], "Expected fatal_issues on modern kick/stereo bleed")
            self.assertFalse(pure_fatal["passed"])
            self.assertLessEqual(pure_fatal["total_score"], 79.9)
            self.assertEqual(pure_fatal["grade"], "C")
            self.assertEqual(pure_fatal["diagnostics"]["hardware_purity"]["severity"], "fatal")
            self.assertTrue(
                any(
                    r.get("id") == "switch_nes_2a03_synth" and r.get("action") == "render_nes_2a03"
                    for r in pure_fatal["remediations"]
                ),
                f"Expected switch_nes_2a03_synth remediation, got {pure_fatal['remediations']!r}",
            )

            # Case C: Same bleed metrics under retro-chip-hybrid -> non-fatal!
            recipe_hybrid = deepcopy(resolve_preset_variant(PRESET_BY_ID["70-kage-cyber-ninja-8bit"], "hd-stereo"))
            recipe_hybrid["duration"] = 16
            compiled_hybrid = compile_musician_recipe(recipe_hybrid, prompt_lang="en")
            hybrid_meta = dict(base_meta)
            hybrid_meta["prompt"] = compiled_hybrid["prompt_en"]
            hybrid_meta["plan"] = dict(base_meta["plan"], caption=compiled_hybrid["prompt_en"])
            with mock.patch("tape_deck.qa_chiptune.extract_chiptune_dsp_metrics", return_value=bleed_dsp):
                hybrid_res = evaluate_track(recipe_hybrid, wav, hybrid_meta, models_dir=empty_models)
            self.assertEqual(hybrid_res["purity_profile"], "retro-chip-hybrid")
            self.assertEqual(hybrid_res["fatal_issues"], [])
            self.assertNotEqual(hybrid_res["diagnostics"]["hardware_purity"]["severity"], "fatal")

    # ------------------------------------------------------------------
    # 5. Audio Tagger HF Noise Percussion De-hallucination & Watch Scores
    # ------------------------------------------------------------------
    def test_audio_tagger_hf_noise_dehallucination_and_watch_scores(self) -> None:
        # Part A: Direct DSP check of _detect_hf_noise_percussion_32k (real numpy when present)
        if HAS_NUMPY:
            assert _REAL_NP is not None
            sr = PANNS_SAMPLE_RATE
            n = sr * 2
            t = _REAL_NP.arange(n, dtype=_REAL_NP.float32) / float(sr)

            # Pure tonal drumless wave (440 Hz + 880 Hz + 1320 Hz only)
            drumless_pcm = (
                0.45 * _REAL_NP.sin(2.0 * math.pi * 440.0 * t)
                + 0.25 * _REAL_NP.sin(2.0 * math.pi * 880.0 * t)
                + 0.15 * _REAL_NP.sin(2.0 * math.pi * 1320.0 * t)
            ).astype(_REAL_NP.float32)
            det_drumless = _detect_hf_noise_percussion_32k(drumless_pcm, sr=sr)
            self.assertFalse(
                det_drumless["has_noise_percussion"],
                f"Drumless pure-tone track should NOT trigger HF noise percussion: {det_drumless}",
            )

            # Same tone + crisp gated broadband white-noise snare/hat bursts every 0.25s
            rng = _REAL_NP.random.default_rng(2026)
            burst_pcm = drumless_pcm.copy()
            burst_len = int(sr * 0.055)
            burst_env = _REAL_NP.exp(-_REAL_NP.arange(burst_len, dtype=_REAL_NP.float32) / (sr * 0.018))
            for step in range(8):
                i0 = int(step * 0.25 * sr)
                raw_noise = rng.standard_normal(burst_len).astype(_REAL_NP.float32)
                # High-pass emphasize 3-10 kHz by first-order difference
                hp_noise = _REAL_NP.diff(raw_noise, prepend=0.0)
                hp_noise /= float(_REAL_NP.max(_REAL_NP.abs(hp_noise)) + 1e-6)
                burst_pcm[i0 : i0 + burst_len] += 0.65 * hp_noise * burst_env
            det_burst = _detect_hf_noise_percussion_32k(burst_pcm, sr=sr)
            self.assertTrue(
                det_burst["has_noise_percussion"],
                f"Broadband HF noise bursts MUST trigger HF noise percussion: {det_burst}",
            )
            self.assertGreaterEqual(det_burst["sfm_burst"], HF_NOISE_PERC_SFM_THRESHOLD)
            self.assertGreaterEqual(det_burst["hi_spike"], HF_NOISE_PERC_SPIKE_THRESHOLD)

            # Also cross-check qa_chiptune.compute_hf_noise_percussion_from_samples agrees
            chip_hf_no = compute_hf_noise_percussion_from_samples(drumless_pcm, sr)
            chip_hf_yes = compute_hf_noise_percussion_from_samples(burst_pcm, sr)
            self.assertTrue(chip_hf_no["available"])
            self.assertFalse(chip_hf_no["has_noise_percussion"])
            self.assertTrue(chip_hf_yes["has_noise_percussion"])

        # Part B: tag_audio_instruments() de-hallucination & watch_scores exposure
        with tempfile.TemporaryDirectory(prefix="v86-tagger-hf-") as tmp:
            tmp_path = Path(tmp)
            wav = _make_dry_mono_nes_wav(tmp_path / "vg.wav", duration=2.0, sr=22050)
            model_path = tmp_path / "panns_mnv2.onnx"
            model_path.write_bytes(b"0" * 16)
            fake_status = {
                "onnx_ready": True,
                "runtime_ready": True,
                "model_path": str(model_path),
                "provider": "onnx-panns",
                "model_size_mb": 20,
            }

            # Build a 527-class probability vector with high VideoGameMusic (272) = 0.65
            # and watch indices set to distinct verifiable probabilities
            probs_527 = [0.0] * 527
            probs_527[272] = 0.65  # Video game music
            probs_527[140] = 0.042  # guitar
            probs_527[163] = 0.025  # drum_machine
            probs_527[168] = 0.011  # kick

            class _FakeNpMat:
                def __init__(self, rows: list[list[float]]) -> None:
                    self._rows = [list(r) for r in rows]
                    self.ndim = 2
                    self.shape = (len(self._rows), len(self._rows[0]) if self._rows else 0)
                    self.size = self.shape[0] * self.shape[1]

                def max(self, axis: int | None = None) -> Any:
                    if axis is None:
                        return max(v for r in self._rows for v in r)
                    return _FakeNpVec([max(r[j] for r in self._rows) for j in range(self.shape[1])])

                def min(self, axis: int | None = None) -> Any:
                    return min(v for r in self._rows for v in r)

                def mean(self, axis: int | None = None) -> Any:
                    return _FakeNpVec(
                        [sum(r[j] for r in self._rows) / len(self._rows) for j in range(self.shape[1])]
                    )

                def reshape(self, *shape: int) -> "_FakeNpMat":
                    if len(shape) == 2 and shape[0] == -1:
                        cols = shape[1]
                        flat = [v for r in self._rows for v in r]
                        return _FakeNpMat([flat[i : i + cols] for i in range(0, len(flat), cols)])
                    return self

                def __getitem__(self, idx: int) -> "_FakeNpVec":
                    return _FakeNpVec(self._rows[idx])

            class _FakeNpVec:
                def __init__(self, data: list[float]) -> None:
                    self._data = list(data)
                    self.ndim = 1
                    self.shape = (len(self._data),)
                    self.size = len(self._data)

                def max(self) -> float:
                    return max(self._data) if self._data else 0.0

                def min(self) -> float:
                    return min(self._data) if self._data else 0.0

                def __getitem__(self, item: Any) -> Any:
                    if isinstance(item, slice):
                        return _FakeNpVec(self._data[item])
                    return self._data[item]

                def __mul__(self, scalar: float) -> "_FakeNpVec":
                    return _FakeNpVec([v * scalar for v in self._data])

                def __rmul__(self, scalar: float) -> "_FakeNpVec":
                    return self.__mul__(scalar)

                def __add__(self, other: "_FakeNpVec") -> "_FakeNpVec":
                    return _FakeNpVec([a + b for a, b in zip(self._data, other._data)])

            def _fake_asarray(obj: Any, dtype: Any = None) -> Any:
                if isinstance(obj, (_FakeNpMat, _FakeNpVec)):
                    return obj
                if isinstance(obj, list) and obj and isinstance(obj[0], list):
                    return _FakeNpMat(obj)
                return _FakeNpVec(list(obj))

            fake_np = types.SimpleNamespace(
                float32=float,
                asarray=_fake_asarray,
                pad=lambda arr, pw, mode="constant": _FakeNpVec(arr._data + [0.0] * int(pw[1])),
                stack=lambda items, axis=0: items,
            )
            fake_ort = types.SimpleNamespace(InferenceSession=mock.Mock())

            class _MockOnnxSession:
                def get_inputs(self) -> list[Any]:
                    return [mock.Mock(name="inp", shape=[None, 160000])]

                def run(self, *_args: Any, **_kwargs: Any) -> list[Any]:
                    if HAS_NUMPY:
                        assert _REAL_NP is not None
                        return [_REAL_NP.asarray([probs_527], dtype=_REAL_NP.float32)]
                    return [[probs_527]]

            injected: dict[str, Any] = {}
            if not HAS_NUMPY:
                injected["numpy"] = fake_np
            if "onnxruntime" not in sys.modules:
                injected["onnxruntime"] = fake_ort

            def _run_tagger(pcm_samples: Any, hf_override: dict[str, Any] | None = None) -> dict[str, Any]:
                patches = [
                    mock.patch("tape_deck.audio_tagger.get_tagger_status", return_value=fake_status),
                    mock.patch("tape_deck.audio_tagger._decode_mono_32k_f32", return_value=pcm_samples),
                    mock.patch("tape_deck.audio_tagger._get_cached_onnx_session", return_value=_MockOnnxSession()),
                    mock.patch.dict(sys.modules, injected),
                ]
                if hf_override is not None:
                    patches.append(
                        mock.patch("tape_deck.audio_tagger._detect_hf_noise_percussion_32k", return_value=hf_override)
                    )
                with patches[0], patches[1], patches[2], patches[3]:
                    if hf_override is not None:
                        with patches[4]:
                            return tag_audio_instruments(wav, require_onnx=True, auto_install=False)
                    return tag_audio_instruments(wav, require_onnx=True, auto_install=False)

            if HAS_NUMPY:
                res_drumless = _run_tagger(drumless_pcm.tolist())
                res_burst = _run_tagger(burst_pcm.tolist())
            else:
                res_drumless = _run_tagger(
                    [0.01] * 32000,
                    hf_override={"has_noise_percussion": False, "sfm_burst": 0.04, "hi_spike": 0.008},
                )
                res_burst = _run_tagger(
                    [0.01] * 32000,
                    hf_override={"has_noise_percussion": True, "sfm_burst": 0.44, "hi_spike": 0.14},
                )

            # Drumless chiptune MUST NOT hallucinate 'crisp 8-bit noise-channel drums'
            drumless_names = [t["name"] for t in res_drumless["tags"]]
            self.assertNotIn("crisp 8-bit noise-channel drums", drumless_names)
            self.assertIn("NES 8-bit square-wave synth lead", drumless_names)
            self.assertIsNotNone(res_drumless["hf_noise_percussion"])
            self.assertFalse(res_drumless["hf_noise_percussion"]["has_noise_percussion"])

            # Crisp HF noise burst chiptune MUST emit 'crisp 8-bit noise-channel drums'
            burst_names = [t["name"] for t in res_burst["tags"]]
            self.assertIn("crisp 8-bit noise-channel drums", burst_names)
            self.assertIsNotNone(res_burst["hf_noise_percussion"])
            self.assertTrue(res_burst["hf_noise_percussion"]["has_noise_percussion"])

            # watch_scores must expose all official AudioSet watch keys accurately
            ws = res_burst["watch_scores"]
            self.assertEqual(set(ws.keys()), set(AUDIOSET_WATCH_INDICES.keys()))
            self.assertAlmostEqual(ws["video_game"], 0.65, places=3)
            self.assertAlmostEqual(ws["guitar"], 0.042, places=3)
            self.assertAlmostEqual(ws["drum_machine"], 0.025, places=3)
            self.assertAlmostEqual(ws["kick"], 0.011, places=3)

    # ------------------------------------------------------------------
    # 6. NES 2A03 ABC Parser & True 5-Channel Hardware Renderer
    # ------------------------------------------------------------------
    def test_nes_synth_abc_parser_and_hardware_renderer(self) -> None:
        # Part A: Pure-Python ABC parser tests (ALWAYS run, no numpy needed)
        p_k1 = parse_abc_score(_K1_DIVERSE_ABC)
        self.assertEqual(p_k1["bpm"], 156.0)
        self.assertEqual(p_k1["key"], "Dm")
        self.assertEqual(p_k1["mode_group"], "minor")
        self.assertEqual(p_k1["beats_per_bar"], 4.0)
        self.assertEqual(p_k1["total_beats"], 64.0)
        self.assertEqual(_infer_style_hint(p_k1, "auto"), "stage1")

        # Verify chord symbols parsed across K1
        chord_syms = {c.symbol for c in p_k1["chords"]}
        self.assertTrue({"Dm", "Bb", "Gm", "A", "C"}.issubset(chord_syms))
        # Verify accidentals (^c = C#5 = MIDI 73) and ties (d'2-d'2 merged into 1.0 beat) and bracketed chord [DFa]2
        mel_midis = [n.midi for n in p_k1["melody"] if n.midi is not None]
        self.assertIn(73, mel_midis, "Expected ^c accidental (MIDI 73)")
        self.assertTrue(
            any(n.midi == 86 and abs(n.dur_beats - 1.0) < 1e-4 for n in p_k1["melody"]),
            "Expected tied d'2-d'2 to merge into a 1.0-beat MIDI 86 note",
        )
        self.assertIn(81, mel_midis, "Expected top note 'a' (MIDI 81) from bracketed chord [DFa]")

        # Modal key signature: Ephryg & Em -> boss style hint
        p_boss = parse_abc_score(_EPHRYG_BOSS_ABC)
        self.assertEqual(p_boss["key"], "Ephryg")
        self.assertEqual(p_boss["mode_group"], "phrygian")
        self.assertEqual(_infer_style_hint(p_boss, "auto"), "boss")

        p_em = parse_abc_score(_K2_MONOTONY_34BAR_ABC)
        self.assertEqual(p_em["key"], "Em")
        self.assertEqual(_infer_style_hint(p_em, "auto"), "boss")

        # Validation errors on invalid arguments (work before numpy import)
        with tempfile.TemporaryDirectory(prefix="v86-nes-err-") as tmp:
            with self.assertRaises(ValueError):
                render_abc_to_nes_2a03(_K1_DIVERSE_ABC, Path(tmp) / "x.wav", drum_mode="bad_mode")
            with self.assertRaises(ValueError):
                render_abc_to_nes_2a03(_K1_DIVERSE_ABC, Path(tmp) / "x.aac")
            with self.assertRaises(ValueError):
                render_abc_to_nes_2a03(_K1_DIVERSE_ABC, Path(tmp) / "x.wav", lead_duty=1.5)

        # Part B: Full end-to-end WAV synthesis + ChiptuneHardwareAnalyzer DSP verification
        if not HAS_NUMPY:
            self.skipTest("numpy unavailable in this Python environment; skipping real NES 2A03 WAV synthesis")

        with tempfile.TemporaryDirectory(prefix="v86-nes-synth-") as tmp:
            tmp_path = Path(tmp)
            for drum_mode in ("full_5ch_dpcm", "lfsr_only"):
                with self.subTest(drum_mode=drum_mode):
                    wav_out = tmp_path / f"k1_{drum_mode}.wav"
                    info = render_abc_to_nes_2a03(
                        _K1_DIVERSE_ABC,
                        wav_out,
                        drum_mode=drum_mode,
                        style_hint="auto",
                    )
                    self.assertTrue(wav_out.is_file())
                    self.assertEqual(info["channels"], 1)
                    self.assertEqual(info["sample_rate"], NES_SAMPLE_RATE)
                    self.assertEqual(info["drum_mode"], drum_mode)
                    self.assertEqual(info["style_hint"], "stage1")

                    with wave.open(str(wav_out), "rb") as wf:
                        self.assertEqual(wf.getnchannels(), 1)
                        self.assertEqual(wf.getframerate(), NES_SAMPLE_RATE)

                    dsp = extract_chiptune_dsp_metrics(wav_out)
                    self.assertIsNotNone(dsp)
                    assert dsp is not None
                    self.assertEqual(dsp["side_ratio"], 0.0, "NES 2A03 render must be strictly mono")

                    hp = evaluate_chiptune_hardware(
                        wav_out,
                        purity_profile="nes-2a03-pure",
                        expect_percussion=True,
                        dsp_metrics=dsp,
                    )
                    self.assertTrue(hp["passed"], f"NES 2A03 {drum_mode} render failed purity QA: {hp}")
                    self.assertEqual(hp["fatal_issues"], [])
                    self.assertTrue(
                        hp["hf_noise_percussion"]["detected"],
                        f"Expected crisp HF LFSR percussion on {drum_mode}: {hp['hf_noise_percussion']}",
                    )
                    self.assertGreaterEqual(hp["hf_noise_percussion"]["sfm_burst"], 0.20)
                    self.assertGreaterEqual(hp["hf_noise_percussion"]["hi_spike"], 0.045)

            # drum_mode="none" -> strict mono, emits advisory missing-percussion warning, NEVER fatal!
            wav_none = tmp_path / "k1_none.wav"
            info_none = render_abc_to_nes_2a03(_K1_DIVERSE_ABC, wav_none, drum_mode="none")
            self.assertEqual(info_none["channels_used"], ["pulse1", "pulse2", "triangle"])
            hp_none = evaluate_chiptune_hardware(
                wav_none,
                purity_profile="nes-2a03-pure",
                expect_percussion=True,
            )
            self.assertEqual(hp_none["fatal_issues"], [], "drum_mode='none' must NEVER emit fatal_issues")
            self.assertFalse(hp_none["hf_noise_percussion"]["detected"])
            self.assertTrue(
                any("LFSR" in w for w in hp_none["warnings"]),
                f"Expected advisory LFSR missing-percussion warning, got {hp_none['warnings']!r}",
            )

            # MP3 encoding check when ffmpeg is present
            if shutil.which("ffmpeg"):
                mp3_out = tmp_path / "boss.mp3"
                mp3_info = render_abc_to_nes_2a03(
                    _EPHRYG_BOSS_ABC,
                    mp3_out,
                    drum_mode="full_5ch_dpcm",
                    style_hint="auto",
                )
                self.assertTrue(mp3_out.is_file())
                self.assertGreater(mp3_out.stat().st_size, 2000)
                self.assertEqual(mp3_info["audio_format"], "mp3")
                self.assertEqual(mp3_info["style_hint"], "boss")

    # ------------------------------------------------------------------
    # 7. CLI `tape-deck nes-render` & Worker RPC `track.renderNesHardware`
    # ------------------------------------------------------------------
    def test_cli_nes_render_and_worker_rpc_render_nes_hardware(self) -> None:
        def _fake_render_abc_to_nes_2a03(
            abc_text: str,
            out_path: Path | str,
            *,
            drum_mode: str = "full_5ch_dpcm",
            style_hint: str = "auto",
            audio_format: str | None = None,
            **_kwargs: Any,
        ) -> dict[str, Any]:
            if drum_mode not in NES_DRUM_MODES:
                raise ValueError(f"Invalid drum_mode {drum_mode!r}")
            dest = Path(out_path)
            parsed = parse_abc_score(abc_text)
            _make_dry_mono_nes_wav(dest, duration=4.0, sr=NES_SAMPLE_RATE, bpm=float(parsed["bpm"]))
            return {
                "output_path": str(dest),
                "audio_format": audio_format or "wav",
                "bpm": float(parsed["bpm"]),
                "key": parsed["key"],
                "duration_seconds": 4.0,
                "drum_mode": drum_mode,
                "style_hint": _infer_style_hint(parsed, style_hint),
                "channels_used": ["pulse1", "pulse2", "triangle", "lfsr_noise", "dpcm"],
                "melody_notes": sum(1 for n in parsed["melody"] if n.midi is not None),
                "chords_count": len(parsed["chords"]),
                "sample_rate": NES_SAMPLE_RATE,
                "channels": 1,
            }

        with tempfile.TemporaryDirectory(prefix="v86-cli-worker-nes-") as tmp:
            tmp_path = Path(tmp)
            home_dir = tmp_path / "home"
            home_dir.mkdir()
            abc_file = tmp_path / "stage1.abc"
            abc_file.write_text(_K1_DIVERSE_ABC, encoding="utf-8")
            cli_out = tmp_path / "cli_stage1.wav"

            # ---- A. CLI `tape-deck nes-render` ----
            buf = io.StringIO()
            env_patch = mock.patch.dict(os.environ, {"TAPE_DECK_HOME": str(home_dir)})
            if HAS_NUMPY:
                with env_patch, redirect_stdout(buf):
                    rc = cli_main(
                        [
                            "nes-render",
                            str(abc_file),
                            "-o",
                            str(cli_out),
                            "--drums",
                            "full_5ch_dpcm",
                            "--style",
                            "auto",
                            "--qa",
                            "--json",
                        ]
                    )
            else:
                with (
                    env_patch,
                    mock.patch("tape_deck.nes_synth.render_abc_to_nes_2a03", side_effect=_fake_render_abc_to_nes_2a03),
                    redirect_stdout(buf),
                ):
                    rc = cli_main(
                        [
                            "nes-render",
                            str(abc_file),
                            "-o",
                            str(cli_out),
                            "--drums",
                            "full_5ch_dpcm",
                            "--style",
                            "auto",
                            "--qa",
                            "--json",
                        ]
                    )
            self.assertEqual(rc, 0)
            cli_payload = json.loads(buf.getvalue())
            self.assertTrue(cli_out.is_file())
            self.assertEqual(cli_payload["output_path"], str(cli_out.resolve()))
            self.assertEqual(cli_payload["drum_mode"], "full_5ch_dpcm")
            self.assertEqual(cli_payload["style_hint"], "stage1")
            self.assertIn("qa", cli_payload)
            self.assertEqual(cli_payload["qa"]["purity_profile"], "nes-2a03-pure")
            if HAS_NUMPY:
                self.assertTrue(cli_payload["qa"]["passed"])
                self.assertEqual(cli_payload["qa"]["fatal_issues"], [])

            # ---- B. Worker RPC `track.renderNesHardware` ----
            worker = StudioWorker(
                home_dir=home_dir,
                bundled_showcase_dir=tmp_path / "no-showcase",
                fixture_mode=True,
            )

            # Error on missing ABC
            with self.assertRaises(AceMusicError) as ctx_no_abc:
                worker.handle("track.renderNesHardware", {"drum_mode": "full_5ch_dpcm"})
            self.assertIn("No ABC score", str(ctx_no_abc.exception))

            # Error on invalid drum_mode
            with self.assertRaises(AceMusicError) as ctx_bad_drums:
                worker.handle(
                    "track.renderNesHardware",
                    {"score_abc": _K1_DIVERSE_ABC, "drum_mode": "acoustic_rock_kit"},
                )
            self.assertIn("Invalid drum_mode", str(ctx_bad_drums.exception))

            # Error on invalid style_hint / audio_format
            with self.assertRaises(AceMusicError):
                worker.handle(
                    "track.renderNesHardware",
                    {"score_abc": _K1_DIVERSE_ABC, "style_hint": "dubstep"},
                )
            with self.assertRaises(AceMusicError):
                worker.handle(
                    "track.renderNesHardware",
                    {"score_abc": _K1_DIVERSE_ABC, "audio_format": "aac"},
                )

            # Seed a parent track in worker.tracks to verify parent inheritance & sidecar .meta.json
            parent_track = {
                "id": "trk-parent-kage",
                "title": "KAGE Stage 1 Draft",
                "template_id": "70-kage-cyber-ninja-8bit",
                "genre_key": "game-retro",
                "bpm": 156,
                "keyscale": "D minor",
                "timesignature": 4,
                "score_abc": _K1_DIVERSE_ABC,
                "prompt": (
                    "Authentic dry monophonic NES 2A03 8-bit chiptune stage loop with "
                    "50% pulse-wave lead, triangle-wave bass, and 15-bit LFSR noise ticks"
                ),
            }
            worker.tracks.insert(0, parent_track)

            rpc_params = {
                "id": "trk-parent-kage",
                "drum_mode": "lfsr_only",
                "style_hint": "auto",
                "audio_format": "wav",
            }
            if HAS_NUMPY:
                rpc_res = worker.handle("track.renderNesHardware", rpc_params)
            else:
                with mock.patch("tape_deck.worker.render_abc_to_nes_2a03", side_effect=_fake_render_abc_to_nes_2a03):
                    rpc_res = worker.handle("track.renderNesHardware", rpc_params)

            self.assertTrue(rpc_res["ok"])
            rec = rpc_res["track"]
            self.assertEqual(rec["render_engine"], "nes-2a03-hardware")
            self.assertEqual(rec["purity_profile"], "nes-2a03-pure")
            self.assertEqual(rec["nes_drum_mode"], "lfsr_only")
            self.assertEqual(rec["parent_track_id"], "trk-parent-kage")
            self.assertEqual(rec["template_id"], "70-kage-cyber-ninja-8bit")
            self.assertIn("NES 2A03", rec["title"])

            out_audio = Path(rec["audio_path"])
            meta_file = out_audio.with_suffix(".meta.json")
            self.assertTrue(out_audio.is_file())
            self.assertTrue(meta_file.is_file())

            saved_meta = json.loads(meta_file.read_text(encoding="utf-8"))
            self.assertEqual(saved_meta["render_engine"], "nes-2a03-hardware")
            self.assertEqual(saved_meta["purity_profile"], "nes-2a03-pure")
            self.assertIn("render", saved_meta)
            self.assertIsInstance(saved_meta.get("qa"), dict)
            qa_card = saved_meta["qa"]
            self.assertEqual(qa_card["analyzer_domain"], "chiptune_hardware")
            self.assertEqual(qa_card["purity_profile"], "nes-2a03-pure")
            self.assertIn("hardware_purity", qa_card["diagnostics"])
            if HAS_NUMPY:
                self.assertTrue(qa_card["diagnostics"]["hardware_purity"]["passed"])
                self.assertEqual(qa_card["fatal_issues"], [])


if __name__ == "__main__":
    unittest.main()
