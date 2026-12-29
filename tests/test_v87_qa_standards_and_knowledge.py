"""V8.7 In-App QA Standards, Empirical Reference Benchmarks & Knowledge Hub Sync test suite.

Covers:
1. ``QA_REFERENCE_BENCHMARKS`` & ``get_qa_reference_benchmarks()`` empirical structure
   (chiptune hardware baselines, 45-track ABC corpus distribution, 3-domain threshold specs).
2. ``build_qa_inspection_payload()`` across all 3 analyzer domains:
   - ``chiptune_hardware`` (5 hardware purity cards + 4 advisory-only ABC cards + engineering + 5-band bars)
   - ``standard_music`` (3-band spectral bars + acoustic cards + engineering + zero hardware purity cards)
   - ``film_sfx`` (engineering cards + zero ABC/chiptune cards)
3. ``evaluate_track_record_qa()`` end-to-end on real WAVs (standard music, chiptune hardware, film SFX)
   confirming additive ``qa_checks`` & ``spectral_bars`` while preserving 4-key ``breakdown``,
   7-key ``metrics`` (music) / 5-key ``metrics`` (SFX), and ``'S'|'A'|'B'|'C'`` grades.
4. ``get_knowledge_payload()`` & ``get_knowledge_hub()`` V8.7 rule sync (``QA-1``..``QA-8``,
   no stale 42-preset counts, ``QA-7`` & ``QA-8`` coverage, and ``qa_benchmarks`` parity).
"""

from __future__ import annotations

import array
import json
import math
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from typing import Any
from unittest import mock

from tape_deck.knowledge import get_knowledge_hub, get_knowledge_payload
from tape_deck.musician import PRESET_BY_ID, compile_musician_recipe
from tape_deck.qa import evaluate_track_record_qa
from tape_deck.qa_standards import (
    QA_REFERENCE_BENCHMARKS,
    QA_STANDARDS_VERSION,
    build_qa_inspection_payload,
    get_qa_reference_benchmarks,
)

try:
    import numpy as _REAL_NP  # type: ignore[import-not-found]  # noqa: F401

    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False


# ---------------------------------------------------------------------------
# Pure-stdlib WAV synthesis helpers (zero numpy/ffmpeg requirement)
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


def _write_stereo_wav(path: Path, sr: int, left: list[float], right: list[float]) -> Path:
    n = min(len(left), len(right))
    buf = bytearray()
    for i in range(n):
        lv = int(round(max(-1.0, min(1.0, left[i])) * 28000.0))
        rv = int(round(max(-1.0, min(1.0, right[i])) * 28000.0))
        buf.extend(struct.pack("<hh", lv, rv))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(buf))
    return path


def _make_balanced_stereo_music_wav(dest: Path, *, duration: float = 16.0, sr: int = 22050) -> Path:
    """Synthesize a clean stereo D-minor music WAV with natural width and balanced spectrum."""
    n = int(round(sr * duration))
    two_pi = 2.0 * math.pi
    beat_period = 60.0 / 120.0
    melody = (587.33, 659.25, 698.46, 880.0, 783.99, 698.46, 659.25, 587.33)
    left = [0.0] * n
    right = [0.0] * n
    for i in range(n):
        t = i / sr
        beat_idx = int(t / beat_period)
        phase = t % beat_period
        env = min(1.0, phase / 0.015) * (0.35 + 0.65 * math.exp(-phase * 3.8))
        f_mel = melody[beat_idx % len(melody)]
        bass = 0.24 * math.sin(two_pi * 146.83 * t)
        pad_l = 0.20 * math.sin(two_pi * 293.66 * t) + 0.16 * math.sin(two_pi * 349.23 * t)
        pad_r = 0.20 * math.sin(two_pi * 293.66 * t + 0.85) + 0.16 * math.sin(two_pi * 440.0 * t + 0.45)
        lead_l = 0.26 * env * math.sin(two_pi * f_mel * t)
        lead_r = 0.22 * env * math.sin(two_pi * f_mel * t + 0.6)
        shimmer = 0.08 * env * math.sin(two_pi * 3520.0 * t)
        left[i] = 0.65 * (bass + pad_l + lead_l + shimmer)
        right[i] = 0.65 * (bass + pad_r + lead_r - 0.5 * shimmer)
    return _write_stereo_wav(dest, sr, left, right)


def _make_dry_mono_chiptune_wav(dest: Path, *, duration: float = 16.0, sr: int = 22050) -> Path:
    """Synthesize a clean dry mono NES-like WAV (triangle bass + pulse melody, zero sub-kick)."""
    n = int(round(sr * duration))
    two_pi = 2.0 * math.pi
    beat_period = 60.0 / 156.0
    melody = (587.33, 659.25, 698.46, 880.0, 987.77, 1046.5, 880.0, 698.46)
    out = [0.0] * n
    for i in range(n):
        t = i / sr
        beat_idx = int(t / beat_period)
        phase = t % beat_period
        env = min(1.0, phase / 0.006) * (0.35 + 0.65 * math.exp(-phase * 5.0))
        f_mel = melody[beat_idx % len(melody)]
        val = (
            0.28 * math.sin(two_pi * 146.83 * t)
            + 0.26 * math.sin(two_pi * 293.66 * t)
            + 0.24 * math.sin(two_pi * 349.23 * t)
            + 0.28 * math.sin(two_pi * f_mel * t)
            + 0.12 * math.sin(two_pi * 3520.0 * t)
        )
        out[i] = 0.55 * env * val
    return _write_mono_wav(dest, sr, out)


def _make_punchy_sfx_wav(dest: Path, *, duration: float = 2.5, sr: int = 22050) -> Path:
    """Synthesize a clean stereo film impact SFX WAV with sharp transient & natural decay."""
    n = int(round(sr * duration))
    two_pi = 2.0 * math.pi
    left = [0.0] * n
    right = [0.0] * n
    for i in range(n):
        t = i / sr
        attack = min(1.0, t / 0.008)
        decay = math.exp(-t * 2.4)
        env = attack * decay
        f_sweep = 180.0 * math.exp(-t * 1.8) + 52.0
        body = 0.55 * math.sin(two_pi * f_sweep * t)
        mid_hit = 0.28 * math.sin(two_pi * 420.0 * t) * math.exp(-t * 7.0)
        air = 0.15 * math.sin(two_pi * 1850.0 * t + 0.7) * math.exp(-t * 9.0)
        left[i] = env * (body + mid_hit + air)
        right[i] = env * (body + 0.9 * mid_hit - 0.8 * air)
    return _write_stereo_wav(dest, sr, left, right)


# K1-style diverse multi-chord ABC (5 chords, 100% unique bars, 0 dead-air)
_K1_DIVERSE_ABC = """X:1
T:K1 Diverse Stage Theme
M:4/4
L:1/16
Q:1/4=156
V: Ins clef=treble name="Ins Melody" snm="Inst."
K:Dm
V: Ins
"Dm"d2f2a2d'2 c'2a2f2e2|"Bb"d2f2b2d'2 c'2b2a2f2|"Gm"g2b2d'2g2 f2e2d2c2|"A"e2^c2A2^c2 e2a2^c'4|
"Dm"a2f2d2a2 g2f2e2d2|"C"c2e2g2c'2 b2a2g2e2|"Bb"f2d2B2d2 f2b2a2g2|"A"a2^g2a2e2 ^c2A2^c2e2|
"Dm"d'2c'2a2f2 d2f2a2d'2|"Gm"b2a2g2f2 g2b2d'2b2|"C"c'2b2g2e2 c2e2g2c'2|"Dm"a2g2f2e2 d2A2d2f2|
"Bb"b2f2d2b2 a2g2f2d2|"Gm"g2d2B2g2 f2e2d2B2|"A"e2a2^c'2e'2 d'2^c'2a2e2|"Dm"d'2a2f2e2 d2A2d4|
"""

# K2-style 34-bar monotony ABC (triggers all 4 WARNING checks, NEVER collapsed=True)
_K2_MONOTONY_ABC = """X:1
T:K2 Monotony Warning Score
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


class TestV87QaStandardsAndKnowledge(unittest.TestCase):
    # ------------------------------------------------------------------
    # 1. QA_REFERENCE_BENCHMARKS & get_qa_reference_benchmarks()
    # ------------------------------------------------------------------
    def test_qa_reference_benchmarks_empirical_structure(self) -> None:
        bench = get_qa_reference_benchmarks()
        self.assertEqual(bench, QA_REFERENCE_BENCHMARKS)
        self.assertEqual(bench["version"], QA_STANDARDS_VERSION)

        # Ensure get_qa_reference_benchmarks() returns an isolated deep copy
        bench["chiptune_hardware_baselines"].append({"id": "mutated-temp"})
        self.assertNotEqual(len(bench["chiptune_hardware_baselines"]), len(QA_REFERENCE_BENCHMARKS["chiptune_hardware_baselines"]))
        bench = get_qa_reference_benchmarks()

        # All 3 top-level sections must exist
        for section in (
            "chiptune_hardware_baselines",
            "abc_corpus_reference",
            "domain_threshold_specs",
        ):
            self.assertIn(section, bench, f"Missing required benchmark section {section!r}")

        # ---- Section A: chiptune_hardware_baselines (>= 6 entries) ----
        baselines = bench["chiptune_hardware_baselines"]
        self.assertIsInstance(baselines, list)
        self.assertGreaterEqual(len(baselines), 6)
        by_id = {row["id"]: row for row in baselines}

        for row in baselines:
            for key in (
                "id",
                "category",
                "label_zh",
                "label_en",
                "sub_20_75_pct",
                "kick_35_95_pct",
                "kick_spike",
                "side_ratio",
                "tri_95_250_pct",
                "hf_sfm_burst",
                "score",
                "grade",
                "status",
                "passed",
                "verdict_zh",
                "verdict_en",
            ):
                self.assertIn(key, row, f"Baseline {row.get('id')} missing key {key!r}")

        # 1990 NES Stage 1 & Boss -> 100.0 S
        for hw_id in ("nes-1990-stage1", "nes-1990-boss"):
            self.assertIn(hw_id, by_id)
            hw = by_id[hw_id]
            self.assertEqual(hw["score"], 100.0)
            self.assertEqual(hw["grade"], "S")
            self.assertEqual(hw["status"], "ok")
            self.assertTrue(hw["passed"])
            self.assertEqual(hw["side_ratio"], 0.0)

        # True 5-ch NES 2A03 Synth -> 100.0 S
        self.assertIn("nes-2a03-synth-stage1", by_id)
        synth_ref = by_id["nes-2a03-synth-stage1"]
        self.assertEqual(synth_ref["score"], 100.0)
        self.assertEqual(synth_ref["grade"], "S")
        self.assertEqual(synth_ref["status"], "ok")
        self.assertTrue(synth_ref["passed"])
        self.assertEqual(synth_ref["side_ratio"], 0.0)
        self.assertGreaterEqual(synth_ref["hf_sfm_burst"], 0.20)

        # Old K1 (76.9 FAIL) & Old K2 (28.0 FAIL)
        self.assertIn("old-k1-ai", by_id)
        old_k1 = by_id["old-k1-ai"]
        self.assertEqual(old_k1["score"], 76.9)
        self.assertEqual(old_k1["status"], "fail")
        self.assertFalse(old_k1["passed"])
        self.assertIn("FAIL", old_k1["verdict_en"])
        self.assertIn("FAIL", old_k1["verdict_zh"])

        self.assertIn("old-k2-ai", by_id)
        old_k2 = by_id["old-k2-ai"]
        self.assertEqual(old_k2["score"], 28.0)
        self.assertEqual(old_k2["status"], "fail")
        self.assertFalse(old_k2["passed"])
        self.assertIn("FAIL", old_k2["verdict_en"])
        self.assertIn("FAIL", old_k2["verdict_zh"])

        # Drumless 3-ch baseline -> WARNING only (still passed, 100.0 S)
        self.assertIn("drumless-3ch-baseline", by_id)
        drumless = by_id["drumless-3ch-baseline"]
        self.assertEqual(drumless["score"], 100.0)
        self.assertEqual(drumless["grade"], "S")
        self.assertEqual(drumless["status"], "warning")
        self.assertTrue(drumless["passed"])
        self.assertLess(drumless["hf_sfm_burst"], 0.20)

        # ---- Section B: abc_corpus_reference (45-track corpus + K1 vs K2) ----
        abc_ref = bench["abc_corpus_reference"]
        self.assertEqual(abc_ref["sample_size"], 45)
        self.assertTrue(abc_ref["title"]["zh-CN"])
        self.assertTrue(abc_ref["title"]["en"])
        self.assertTrue(abc_ref["summary"]["zh-CN"])
        self.assertTrue(abc_ref["summary"]["en"])

        abc_metrics = abc_ref["metrics"]
        self.assertIn("unique_chords", abc_metrics)
        for q_key in ("p10", "p25", "median", "p75"):
            self.assertIn(q_key, abc_metrics["unique_chords"])
            self.assertIn(q_key, abc_metrics["unique_bar_ratio"])
        self.assertEqual(abc_metrics["unique_chords"]["p10"], 1)
        self.assertEqual(abc_metrics["unique_chords"]["p25"], 3)
        self.assertEqual(abc_metrics["unique_chords"]["median"], 5)
        self.assertEqual(abc_metrics["unique_chords"]["p75"], 7)

        self.assertAlmostEqual(abc_metrics["unique_bar_ratio"]["p10"], 22.9, places=1)
        self.assertAlmostEqual(abc_metrics["unique_bar_ratio"]["p25"], 41.9, places=1)
        self.assertAlmostEqual(abc_metrics["unique_bar_ratio"]["median"], 64.4, places=1)
        self.assertAlmostEqual(abc_metrics["unique_bar_ratio"]["p75"], 86.8, places=1)

        self.assertIn("dead_air_rest_ratio", abc_metrics)
        self.assertIn("median", abc_metrics["dead_air_rest_ratio"])
        self.assertIn("max_2bar_loop_repeats", abc_metrics)

        examples_by_id = {ex["id"]: ex for ex in abc_ref["examples"]}
        self.assertIn("k1-diverse-ref", examples_by_id)
        self.assertIn("k2-monotony-ref", examples_by_id)
        k1_ex = examples_by_id["k1-diverse-ref"]
        k2_ex = examples_by_id["k2-monotony-ref"]
        self.assertEqual(k1_ex["status"], "ok")
        self.assertEqual(k2_ex["status"], "warning")
        self.assertGreater(k1_ex["unique_chords"], k2_ex["unique_chords"])
        self.assertGreater(k1_ex["unique_bar_ratio_pct"], k2_ex["unique_bar_ratio_pct"])
        self.assertLess(k1_ex["dead_air_rest_ratio_pct"], k2_ex["dead_air_rest_ratio_pct"])

        # ---- Section C: domain_threshold_specs (all 3 domains) ----
        specs = bench["domain_threshold_specs"]
        self.assertEqual(set(specs.keys()), {"standard_music", "chiptune_hardware", "film_sfx"})
        for dom_key in ("standard_music", "chiptune_hardware", "film_sfx"):
            dom = specs[dom_key]
            self.assertEqual(dom["domain"], dom_key)
            self.assertTrue(dom["title"]["zh-CN"])
            self.assertTrue(dom["title"]["en"])
            self.assertTrue(dom["rubric"]["zh-CN"])
            self.assertTrue(dom["rubric"]["en"])
            self.assertGreaterEqual(len(dom["metrics"]), 5)
            for m in dom["metrics"]:
                self.assertIn(m["severity"], ("hard_gate", "advisory_warning"))
                self.assertTrue(m["label_zh"] and m["label_en"])
                self.assertTrue(m["threshold_zh"] and m["threshold_en"])
                self.assertTrue(m["reference_zh"] and m["reference_en"])

        chip_spec_ids = {m["id"] for m in specs["chiptune_hardware"]["metrics"]}
        self.assertEqual(
            chip_spec_ids,
            {"chip_sub_20_75", "chip_kick_35_95", "chip_kick_spike", "chip_side_mid", "chip_lfsr_sfm"},
        )
        lfsr_spec = next(m for m in specs["chiptune_hardware"]["metrics"] if m["id"] == "chip_lfsr_sfm")
        self.assertEqual(lfsr_spec["severity"], "advisory_warning")

    # ------------------------------------------------------------------
    # 2. build_qa_inspection_payload() across all 3 analyzer domains
    # ------------------------------------------------------------------
    def test_build_qa_inspection_payload_chiptune_abc_and_engineering(self) -> None:
        # ---- Case A: chiptune_hardware (nes-2a03-pure) with modern-kick bleed + K2 ABC monotony warning ----
        chiptune_qa_payload: dict[str, Any] = {
            "kind": "music",
            "analyzer_domain": "chiptune_hardware",
            "purity_profile": "nes-2a03-pure",
            "metrics": {
                "rms_dbfs": -15.2,
                "crest_db": 11.4,
                "clipped_ratio": 0.0,
                "stereo_width": 0.24,
                "scale_chroma_energy": 0.71,
            },
            "diagnostics": {
                "hardware_purity": {
                    "purity_profile": "nes-2a03-pure",
                    "severity": "fatal",
                    "passed": False,
                    "metrics": {
                        "sub_20_75_pct": 14.2,
                        "kick_35_95_pct": 21.6,
                        "kick_spike": 0.227,
                        "side_ratio": 0.244,
                        "bass_95_250_pct": 30.2,
                        "mid_250_2k_pct": 26.0,
                        "hi_2k_8k_pct": 8.0,
                        "hf_sfm_burst": 0.085,
                        "hf_hi_spike": 0.018,
                    },
                    "hf_noise_percussion": {
                        "expected": True,
                        "detected": False,
                        "sfm_burst": 0.085,
                        "hi_spike": 0.018,
                    },
                },
                "abc_melody": {
                    "checked": True,
                    "collapsed": False,
                    "bar_count": 34,
                    "unique_chords": 1,
                    "unique_bar_ratio": 0.229,
                    "dead_air_rest_ratio": 0.286,
                    "max_2bar_loop_repeats": 6,
                    "warnings": [
                        "single_chord_stasis: only 1 chord across 34 bars",
                        "low_bar_diversity: 22.9% unique bars (< 35%)",
                        "excessive_rest_bars: 28.6% rest-heavy bars (> 25%)",
                        "copy_paste_2bar_loop: identical 2-bar cell repeated 6x (>= 4)",
                    ],
                },
                "modal_fit": {"status": "ok", "scale_chroma_energy": 0.71},
            },
        }

        chip_insp = build_qa_inspection_payload(chiptune_qa_payload)
        chip_checks = {c["id"]: c for c in chip_insp["checks"]}

        # All 5 hardware purity cards present
        hw_ids = ("chip_sub_20_75", "chip_kick_35_95", "chip_kick_spike", "chip_side_mid", "chip_lfsr_sfm")
        for cid in hw_ids:
            self.assertIn(cid, chip_checks, f"Missing chiptune hardware card {cid!r}")
            self.assertEqual(chip_checks[cid]["group"], "hardware_purity")

        # 4 strict hardware bleed sensors must fail (not advisory); 5th LFSR must be warning & advisory (NEVER fail!)
        for strict_id in ("chip_sub_20_75", "chip_kick_35_95", "chip_kick_spike", "chip_side_mid"):
            self.assertEqual(chip_checks[strict_id]["status"], "fail", f"Expected {strict_id} to fail on bleed")
            self.assertFalse(chip_checks[strict_id]["is_advisory"])

        self.assertEqual(chip_checks["chip_lfsr_sfm"]["status"], "warning")
        self.assertTrue(chip_checks["chip_lfsr_sfm"]["is_advisory"])

        # All 4 ABC advisory cards present — ALL is_advisory=True and status="warning", NEVER "fail"!
        abc_ids = ("abc_unique_chords", "abc_unique_bar_ratio", "abc_dead_air_ratio", "abc_2bar_repeats")
        for aid in abc_ids:
            self.assertIn(aid, chip_checks, f"Missing ABC advisory card {aid!r}")
            card = chip_checks[aid]
            self.assertEqual(card["group"], "abc_musicality")
            self.assertTrue(card["is_advisory"], f"{aid} must have is_advisory=True")
            self.assertEqual(card["status"], "warning", f"{aid} must be 'warning', never 'fail'")
            self.assertNotEqual(card["status"], "fail")

        # Engineering cards present
        for eid in ("eng_rms", "eng_clipping", "eng_crest"):
            self.assertIn(eid, chip_checks, f"Missing engineering card {eid!r}")
            self.assertEqual(chip_checks[eid]["group"], "engineering")
            self.assertEqual(chip_checks[eid]["status"], "ok")

        # Stereo width card must NOT appear on chiptune_hardware (only standard_music)
        self.assertNotIn("ac_stereo_width", chip_checks)

        # 5 chiptune spectral_bars covering 20-75Hz, 35-95Hz, 95-250Hz, 250-2kHz, 2-8kHz
        chip_bars = chip_insp["spectral_bars"]
        self.assertEqual(len(chip_bars), 5)
        self.assertEqual(
            [b["id"] for b in chip_bars],
            ["sub_20_75", "kick_35_95", "bass_95_250", "mid_250_2k", "hi_2k_8k"],
        )
        for bar, band_label in zip(chip_bars, ("20-75Hz", "35-95Hz", "95-250Hz", "250-2kHz", "2-8kHz")):
            self.assertIn(band_label, bar["label_en"])
            self.assertIn(band_label, bar["label_zh"])
        self.assertEqual(chip_bars[0]["tone"], "fail")
        self.assertEqual(chip_bars[1]["tone"], "fail")

        # Bilingual completeness check across every card
        for card in chip_insp["checks"]:
            for fld in ("label_zh", "label_en", "value_text", "threshold_text_zh", "threshold_text_en", "reference_zh", "reference_en"):
                self.assertTrue(str(card.get(fld) or "").strip(), f"Card {card['id']} missing {fld!r}")

        # Loop-mode threshold wording check
        loop_insp = build_qa_inspection_payload(chiptune_qa_payload, loop_mode=True)
        loop_checks = {c["id"]: c for c in loop_insp["checks"]}
        self.assertIn("25%", loop_checks["abc_unique_bar_ratio"]["threshold_text_en"])
        self.assertIn("6×", loop_checks["abc_2bar_repeats"]["threshold_text_en"])

        # ---- Case B: standard_music QA payload ----
        std_qa_payload: dict[str, Any] = {
            "kind": "music",
            "analyzer_domain": "standard_music",
            "purity_profile": "none",
            "metrics": {
                "rms_dbfs": -16.0,
                "crest_db": 13.2,
                "clipped_ratio": 0.0,
                "stereo_width": 0.22,
                "scale_chroma_energy": 0.68,
            },
            "diagnostics": {
                "spectral_bands": {
                    "low": 0.34,
                    "mid": 0.48,
                    "high": 0.18,
                    "status": "ok",
                },
                "modal_fit": {
                    "status": "ok",
                    "scale_chroma_energy": 0.68,
                },
            },
        }
        std_insp = build_qa_inspection_payload(std_qa_payload)
        std_checks = {c["id"]: c for c in std_insp["checks"]}

        # Zero hardware_purity cards
        self.assertEqual(
            [c for c in std_insp["checks"] if c["group"] == "hardware_purity"],
            [],
        )
        # Acoustic cards present
        self.assertIn("ac_stereo_width", std_checks)
        self.assertEqual(std_checks["ac_stereo_width"]["group"], "acoustic")
        self.assertEqual(std_checks["ac_stereo_width"]["status"], "ok")
        self.assertIn("ac_modal_fit", std_checks)
        self.assertEqual(std_checks["ac_modal_fit"]["group"], "acoustic")
        self.assertEqual(std_checks["ac_modal_fit"]["status"], "ok")
        # Engineering cards present
        for eid in ("eng_rms", "eng_clipping", "eng_crest"):
            self.assertIn(eid, std_checks)
        # 3-band spectral_bars (low/mid/high)
        std_bars = std_insp["spectral_bars"]
        self.assertEqual(len(std_bars), 3)
        self.assertEqual([b["id"] for b in std_bars], ["low_30_250", "mid_250_2k", "high_2k_10k"])
        self.assertAlmostEqual(std_bars[0]["pct"], 34.0, places=1)
        self.assertAlmostEqual(std_bars[1]["pct"], 48.0, places=1)
        self.assertAlmostEqual(std_bars[2]["pct"], 18.0, places=1)

        # ---- Case C: film_sfx QA payload ----
        sfx_qa_payload: dict[str, Any] = {
            "kind": "sfx",
            "analyzer_domain": "film_sfx",
            "purity_profile": "none",
            "metrics": {
                "rms_dbfs": -18.5,
                "peak_dbfs": -1.0,
                "clipped_ratio": 0.0,
                "duration_seconds": 2.5,
                "spectral_centroid_hz": 680.0,
            },
        }
        sfx_insp = build_qa_inspection_payload(sfx_qa_payload)
        sfx_checks = {c["id"]: c for c in sfx_insp["checks"]}

        # Engineering cards present (crest computed automatically from peak - rms)
        for eid in ("eng_rms", "eng_clipping", "eng_crest"):
            self.assertIn(eid, sfx_checks, f"Missing SFX engineering card {eid!r}")
            self.assertEqual(sfx_checks[eid]["group"], "engineering")
            self.assertEqual(sfx_checks[eid]["status"], "ok")
        self.assertAlmostEqual(sfx_checks["eng_crest"]["value"], 17.5, places=1)

        # Zero ABC or chiptune cards (and no acoustic music cards)
        self.assertEqual([c for c in sfx_insp["checks"] if c["group"] == "abc_musicality"], [])
        self.assertEqual([c for c in sfx_insp["checks"] if c["group"] == "hardware_purity"], [])
        self.assertEqual([c for c in sfx_insp["checks"] if c["group"] == "acoustic"], [])

        # Defensive check for non-dict input
        self.assertEqual(build_qa_inspection_payload(None), {"checks": [], "spectral_bars": []})  # type: ignore[arg-type]

    # ------------------------------------------------------------------
    # 3. evaluate_track_record_qa() on real WAVs (music + chiptune + SFX)
    # ------------------------------------------------------------------
    def test_evaluate_track_record_qa_attaches_qa_checks_and_spectral_bars(self) -> None:
        with tempfile.TemporaryDirectory(prefix="v87-qa-record-wavs-") as tmp:
            tmp_path = Path(tmp)
            empty_models = tmp_path / "empty_models"
            empty_models.mkdir()

            music_wav = _make_balanced_stereo_music_wav(tmp_path / "std_music.wav", duration=16.0)
            chip_wav = _make_dry_mono_chiptune_wav(tmp_path / "chip_nes.wav", duration=16.0)
            sfx_wav = _make_punchy_sfx_wav(tmp_path / "impact_sfx.wav", duration=2.5)

            # ---- A. Standard Music track ----
            std_preset = PRESET_BY_ID["05-cyber-stealth-bgm"]
            std_compiled = compile_musician_recipe(std_preset, prompt_lang="en")
            std_track = {
                "id": "trk-v87-std-music",
                "title": "Cyber Stealth Standard Music",
                "template_id": "05-cyber-stealth-bgm",
                "creation_mode": "instrumental",
                "audio_path": str(music_wav),
                "prompt": std_compiled["prompt_en"],
                "bpm": 120,
                "keyscale": "D minor",
                "timesignature": "4/4",
                "duration": 16,
                "duration_seconds": 16.0,
                "instrumental": True,
                "score_abc": _K1_DIVERSE_ABC,
                "plan": {
                    "bpm": 120,
                    "keyscale": "D minor",
                    "timesignature": "4/4",
                    "duration": 16.0,
                    "language": "zxx",
                    "caption": std_compiled["prompt_en"],
                },
            }
            std_card = evaluate_track_record_qa(std_track, models_dir=empty_models)
            self.assertIsNotNone(std_card)
            assert std_card is not None
            self.assertEqual(std_card["kind"], "music")
            self.assertEqual(std_card["analyzer_domain"], "standard_music")
            self.assertIn(std_card["grade"], ("S", "A", "B", "C"))
            self.assertEqual(
                set(std_card["breakdown"].keys()),
                {"plan_adherence", "audio_fidelity", "semantic_alignment", "acoustic_profile"},
            )
            self.assertEqual(
                set(std_card["metrics"].keys()),
                {
                    "rms_dbfs",
                    "crest_db",
                    "clipped_ratio",
                    "stereo_width",
                    "onset_density_hz",
                    "spectral_centroid_hz",
                    "scale_chroma_energy",
                },
            )
            self.assertIsInstance(std_card.get("qa_checks"), list)
            self.assertTrue(std_card["qa_checks"])
            std_check_ids = {c["id"] for c in std_card["qa_checks"]}
            for req_id in ("eng_rms", "eng_clipping", "eng_crest", "ac_stereo_width", "ac_modal_fit"):
                self.assertIn(req_id, std_check_ids)
            self.assertEqual([c for c in std_card["qa_checks"] if c["group"] == "hardware_purity"], [])
            self.assertIsInstance(std_card.get("spectral_bars"), list)
            self.assertEqual(len(std_card["spectral_bars"]), 3)
            self.assertEqual(
                [b["id"] for b in std_card["spectral_bars"]],
                ["low_30_250", "mid_250_2k", "high_2k_10k"],
            )

            # ---- B. Chiptune Hardware track (nes-2a03-pure + K2 monotony ABC) ----
            chip_preset = PRESET_BY_ID["70-kage-cyber-ninja-8bit"]
            chip_compiled = compile_musician_recipe(chip_preset, prompt_lang="en")
            chip_track = {
                "id": "trk-v87-chip-nes",
                "title": "KAGE Stage 1 Chiptune",
                "template_id": "70-kage-cyber-ninja-8bit",
                "creation_mode": "instrumental",
                "audio_path": str(chip_wav),
                "prompt": chip_compiled["prompt_en"],
                "bpm": 156,
                "keyscale": "D minor",
                "timesignature": "4/4",
                "duration": 16,
                "duration_seconds": 16.0,
                "instrumental": True,
                "score_abc": _K2_MONOTONY_ABC,
                "plan": {
                    "bpm": 156,
                    "keyscale": "D minor",
                    "timesignature": "4/4",
                    "duration": 16.0,
                    "language": "zxx",
                    "caption": chip_compiled["prompt_en"],
                },
            }
            if HAS_NUMPY:
                chip_card = evaluate_track_record_qa(chip_track, models_dir=empty_models)
            else:
                fallback_dsp = {
                    "side_ratio": 0.0,
                    "sub_20_75_pct": 0.8,
                    "kick_35_95_pct": 2.4,
                    "bass_95_250_pct": 54.0,
                    "mid_250_2k_pct": 33.8,
                    "hi_2k_8k_pct": 9.0,
                    "air_8k_pct": 0.0,
                    "kick_crest": 2.1,
                    "kick_spike": 0.08,
                    "hf_sfm_burst": 0.06,
                    "hf_hi_spike": 0.02,
                    "hf_3k_10k_pct": 6.0,
                    "has_hf_noise_percussion": False,
                }
                with mock.patch("tape_deck.qa_chiptune.extract_chiptune_dsp_metrics", return_value=fallback_dsp):
                    chip_card = evaluate_track_record_qa(chip_track, models_dir=empty_models)

            self.assertIsNotNone(chip_card)
            assert chip_card is not None
            self.assertEqual(chip_card["kind"], "music")
            self.assertEqual(chip_card["analyzer_domain"], "chiptune_hardware")
            self.assertEqual(chip_card["purity_profile"], "nes-2a03-pure")
            self.assertIn(chip_card["grade"], ("S", "A", "B", "C"))
            self.assertEqual(
                set(chip_card["breakdown"].keys()),
                {"plan_adherence", "audio_fidelity", "semantic_alignment", "acoustic_profile"},
            )
            self.assertEqual(
                set(chip_card["metrics"].keys()),
                {
                    "rms_dbfs",
                    "crest_db",
                    "clipped_ratio",
                    "stereo_width",
                    "onset_density_hz",
                    "spectral_centroid_hz",
                    "scale_chroma_energy",
                },
            )
            chip_checks_by_id = {c["id"]: c for c in chip_card["qa_checks"]}
            for req_hw in ("chip_sub_20_75", "chip_kick_35_95", "chip_kick_spike", "chip_side_mid", "chip_lfsr_sfm"):
                self.assertIn(req_hw, chip_checks_by_id)
            for req_abc in ("abc_unique_chords", "abc_unique_bar_ratio", "abc_dead_air_ratio", "abc_2bar_repeats"):
                self.assertIn(req_abc, chip_checks_by_id)
                self.assertTrue(chip_checks_by_id[req_abc]["is_advisory"])
                self.assertEqual(chip_checks_by_id[req_abc]["status"], "warning")
            for req_eng in ("eng_rms", "eng_clipping", "eng_crest"):
                self.assertIn(req_eng, chip_checks_by_id)
            self.assertEqual(len(chip_card["spectral_bars"]), 5)
            self.assertEqual(
                [b["id"] for b in chip_card["spectral_bars"]],
                ["sub_20_75", "kick_35_95", "bass_95_250", "mid_250_2k", "hi_2k_8k"],
            )

            # ---- C. Film SFX track ----
            sfx_track = {
                "id": "trk-v87-film-sfx",
                "title": "Cinema Boom Braam SFX",
                "creation_mode": "sfx",
                "genre_key": "sfx-cinema-film",
                "audio_path": str(sfx_wav),
                "duration": 2.5,
                "duration_seconds": 2.5,
                "plan": {},
            }
            sfx_card = evaluate_track_record_qa(sfx_track, models_dir=empty_models)
            self.assertIsNotNone(sfx_card)
            assert sfx_card is not None
            self.assertEqual(sfx_card["kind"], "sfx")
            self.assertEqual(sfx_card["analyzer_domain"], "film_sfx")
            self.assertIn(sfx_card["grade"], ("S", "A", "B", "C"))
            self.assertEqual(
                set(sfx_card["breakdown"].keys()),
                {"duration_fit", "signal_quality", "spectral_fit", "envelope_fit"},
            )
            self.assertEqual(
                set(sfx_card["metrics"].keys()),
                {"rms_dbfs", "peak_dbfs", "clipped_ratio", "duration_seconds", "spectral_centroid_hz"},
            )
            self.assertIsInstance(sfx_card.get("qa_checks"), list)
            self.assertIsInstance(sfx_card.get("spectral_bars"), list)
            sfx_check_ids = {c["id"] for c in sfx_card["qa_checks"]}
            for req_eng in ("eng_rms", "eng_clipping", "eng_crest"):
                self.assertIn(req_eng, sfx_check_ids)
            self.assertEqual([c for c in sfx_card["qa_checks"] if c["group"] == "hardware_purity"], [])
            self.assertEqual([c for c in sfx_card["qa_checks"] if c["group"] == "abc_musicality"], [])

    # ------------------------------------------------------------------
    # 4. Knowledge Hub V8.7 rules & QA benchmarks sync
    # ------------------------------------------------------------------
    def test_knowledge_hub_v87_rules_and_benchmarks_synced(self) -> None:
        payload = get_knowledge_payload()
        hub = get_knowledge_hub()
        self.assertEqual(payload, hub)

        # Verify QA-1..QA-8 present in order
        rules = payload.get("qa_rules") or []
        rule_ids = [r.get("id") for r in rules]
        self.assertEqual(rule_ids, [f"QA-{i}" for i in range(1, 9)])

        # Zero stale "42 presets" / "42 预设" / "42 套" anywhere in serialized knowledge payload
        serialized = json.dumps(payload, ensure_ascii=False)
        for stale in ("42 presets", "42 预设", "42 套", "42 recipes"):
            self.assertNotIn(stale, serialized, f"Found stale preset count {stale!r} in Knowledge Hub payload")

        rules_by_id = {r["id"]: r for r in rules}

        # QA-7: 3-domain pluggable QA & 5-sensor chiptune hardware purity
        qa7 = rules_by_id["QA-7"]
        qa7_en = f"{qa7['title']['en']} {qa7['threshold']} {qa7['detail']['en']}"
        qa7_zh = f"{qa7['title']['zh-CN']} {qa7['detail']['zh-CN']}"
        for tok in ("standard_music", "chiptune_hardware", "film_sfx", "nes-2a03-pure", "LFSR", "sfm_burst", "side/mid"):
            self.assertIn(tok, qa7_en, f"QA-7 English text missing {tok!r}")
        self.assertIn("5 传感", qa7_zh)
        self.assertIn("1990 NES 2A03", qa7_zh)

        # QA-8: ABC anti-monotony WARNING-only standard & 45-track corpus reference
        qa8 = rules_by_id["QA-8"]
        qa8_en = f"{qa8['title']['en']} {qa8['threshold']} {qa8['detail']['en']}"
        qa8_zh = f"{qa8['title']['zh-CN']} {qa8['detail']['zh-CN']}"
        for tok in ("WARNING", "-6.0", "45", "64.4%", "K1", "K2"):
            self.assertIn(tok, qa8_en, f"QA-8 English text missing {tok!r}")
        self.assertIn("WARNING", qa8_zh)
        self.assertIn("45", qa8_zh)

        # qa_benchmarks matches QA_REFERENCE_BENCHMARKS and is an isolated deep copy
        self.assertIn("qa_benchmarks", payload)
        self.assertEqual(payload["qa_benchmarks"], QA_REFERENCE_BENCHMARKS)
        self.assertEqual(hub["qa_benchmarks"], QA_REFERENCE_BENCHMARKS)
        payload["qa_benchmarks"]["version"] = "mutated"
        self.assertEqual(QA_REFERENCE_BENCHMARKS["version"], QA_STANDARDS_VERSION)


if __name__ == "__main__":
    unittest.main()
