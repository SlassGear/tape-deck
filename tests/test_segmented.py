"""Unit tests for tape_deck.segmented (plan, ABC slicing, crossfade stitching, orchestration)."""

from __future__ import annotations

import array
import json
import math
import shutil
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tape_deck.abc_skeleton import generate_abc_skeleton, validate_abc_bar_ticks
from tape_deck.catalog_v4 import _estimate_abc_score_bars
from tape_deck.client import GenerationResult
from tape_deck.qa import evaluate_track
from tape_deck.segmented import (
    _decode_wav_stdlib_stereo_f32,
    generate_segmented_track,
    plan_segmented_stages,
    slice_abc_for_section,
    stitch_audio_segments,
)


def _write_stereo_sine_wav(
    path: Path,
    *,
    duration_seconds: float,
    freq_hz: float = 440.0,
    amplitude: float = 0.25,
    sample_rate: int = 44100,
    phase_offset: float = 0.0,
    right_freq_hz: float | None = None,
) -> Path:
    """Create a deterministic stereo 16-bit PCM WAV sine-wave fixture."""
    path.parent.mkdir(parents=True, exist_ok=True)
    n_frames = max(1, int(round(duration_seconds * sample_rate)))
    rf = right_freq_hz if right_freq_hz is not None else freq_hz
    pcm = array.array("h", [0]) * (n_frames * 2)
    two_pi = 2.0 * math.pi
    for i in range(n_frames):
        t = i / float(sample_rate)
        l_val = max(-1.0, min(1.0, amplitude * math.sin(two_pi * freq_hz * t + phase_offset)))
        r_val = max(-1.0, min(1.0, amplitude * math.sin(two_pi * rf * t + phase_offset)))
        pcm[i * 2] = int(round(l_val * 32767.0))
        pcm[i * 2 + 1] = int(round(r_val * 32767.0))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())
    return path


SAMPLE_MULTI_SECTION_ABC = """X:1
T:Wuxia Dawn
M:4/4
L:1/16
Q:1/4=120
V: Vocal clef=treble name="Lead" snm="Ld"
V: Ins clef=treble name="Guzheng" snm="Gz"
K:Dm
% Intro
V: Vocal
"Dm"z16 | "C"z16 |
V: Ins
D4 F4 A4 d4 | c4 A4 G4 F4 |
% Verse
V: Vocal
"Dm"D4 F4 A8 | "Bb"B4 A4 G4 F4 |
V: Ins
D4 A4 d4 A4 | B4 F4 d4 B4 |
% Chorus
V: Vocal
"F"f4 e4 d4 c4 | "C"e4 d4 c4 G4 |
V: Ins
F4 c4 f4 c4 | C4 G4 c4 e4 |
% Outro
V: Vocal
"Dm"d8 A8 | "Dm"D16 |
V: Ins
D4 F4 A4 d4 | D16 |
"""

SAMPLE_SINGLE_VOICE_ABC = """X:1
T:Simple Theme
M:3/4
L:1/16
Q:1/4=108
K:Am
% Intro
"Am"A4 c4 e4 | "E"B4 d4 e4 |
% Climax
"F"f4 e4 c4 | "G"g4 d4 B4 ||
% Outro
"Am"e4 c4 A4 | "Am"A12 |
"""


class TestPlanSegmentedStages(unittest.TestCase):
    def test_fallback_six_stage_defaults_and_bar_math_4_4(self) -> None:
        plans = plan_segmented_stages({})
        self.assertEqual(len(plans), 6)

        expected_sec_per_bar = (16.0 / 4.0) * (60.0 / 118.0)
        expected_total_bars = round(90.0 / expected_sec_per_bar)
        self.assertEqual(sum(p["bar_count"] for p in plans), expected_total_bars)

        expected_gains = [-2.0, 0.0, 0.5, 1.5, -2.5, -2.5]
        bar_cursor = 1
        for idx, p in enumerate(plans):
            self.assertEqual(p["bpm"], 118)
            self.assertEqual(p["keyscale"], "D minor")
            self.assertEqual(p["timesignature"], 4)
            self.assertGreaterEqual(p["bar_count"], 2)
            self.assertEqual(p["start_bar"], bar_cursor)
            bar_cursor += p["bar_count"]

            self.assertAlmostEqual(p["sec_per_bar"], expected_sec_per_bar, places=5)
            self.assertAlmostEqual(p["target_seconds"], p["bar_count"] * expected_sec_per_bar, places=3)
            self.assertGreaterEqual(p["render_duration"], 12.0)
            self.assertEqual(p["target_gain_db"], expected_gains[idx])
            self.assertTrue(p["section_caption"].strip())
            self.assertEqual(p["plan_caption"], p["section_caption"])
            self.assertTrue(p["plan_caption_prompt"])
            self.assertIsNone(p["abc_slice"])

    def test_3_4_and_6_8_timesignature_bar_math_and_short_stage_padding(self) -> None:
        for ts in (3, 6, "3/4", "6/8"):
            comp = {
                "bpm": 120,
                "keyscale": "A minor",
                "timesignature": ts,
                "duration": 24.0,
                "stages": [
                    {"id": "s1", "tag": "Intro", "enabled": True, "blocks": [], "customCue": "solo harp"},
                    {"id": "s2", "tag": "Climax", "enabled": True, "blocks": [], "customCue": "full strings"},
                    {"id": "s3", "tag": "Outro", "enabled": True, "blocks": [], "customCue": "soft dissolve"},
                ],
            }
            plans = plan_segmented_stages(comp, pad_seconds=2.0, crossfade_seconds=0.65)
            self.assertEqual(len(plans), 3)
            # 12 ticks / 4.0 * (60 / 120) = 1.5s per bar
            expected_spb = 1.5
            for p in plans:
                self.assertAlmostEqual(p["sec_per_bar"], expected_spb, places=5)
                self.assertGreaterEqual(p["bar_count"], 2)
                self.assertAlmostEqual(p["target_seconds"], p["bar_count"] * expected_spb, places=3)
                # ACE-Music Flash minimum 12s render duration even when target_seconds < 10s
                self.assertGreaterEqual(p["render_duration"], 12.0)
                if p["target_seconds"] < 10.0:
                    self.assertEqual(p["render_duration"], 12.0)

    def test_section_captions_are_non_contradictory_and_drop_global_arc(self) -> None:
        comp = {
            "styleEn": "Guofeng wuxia cinematic orchestral",
            "bpm": 112,
            "keyscale": "D minor",
            "timesignature": 4,
            "duration": 96.0,
            "instrumental": True,
            "globalBlocks": [
                {"kind": "mode", "value": "chinese-pentatonic", "labelEn": "Chinese pentatonic mode", "enabled": True},
                {"kind": "instrument", "role": "lead", "value": "guzheng", "enabled": True},
                {"kind": "instrument", "role": "rhythm", "value": "thunderous taiko war drums", "enabled": True},
                {"kind": "arc", "value": "GLOBAL_ARC_SHOULD_NOT_LEAK_INTO_STAGES", "enabled": True},
                {"kind": "mixing", "value": "wide concert hall reverb", "enabled": True},
            ],
            "stages": [
                {
                    "id": "stg-1",
                    "tag": "Intro",
                    "enabled": True,
                    "blocks": [{"kind": "instrument", "value": "guzheng", "labelEn": "guzheng", "enabled": True}],
                    "customCue": "solo guzheng",
                },
                {
                    "id": "stg-2",
                    "tag": "Climax",
                    "enabled": True,
                    "blocks": [],
                    "customCue": "soaring heroic finale",
                },
                {
                    "id": "stg-3",
                    "tag": "Interlude",
                    "enabled": True,
                    "blocks": [],
                    "customCue": "bamboo flute whisper",
                },
                {
                    "id": "stg-4",
                    "tag": "DisabledStage",
                    "enabled": False,
                    "blocks": [],
                    "customCue": "ignored",
                },
                {
                    "id": "stg-5",
                    "tag": "Outro",
                    "enabled": True,
                    "blocks": [],
                    "customCue": "lingering harmonics",
                },
            ],
        }
        plans = plan_segmented_stages(comp)
        self.assertEqual([p["tag"] for p in plans], ["Intro", "Climax", "Interlude", "Outro"])
        self.assertEqual([p["target_gain_db"] for p in plans], [-2.0, 1.5, -2.5, -2.5])

        intro_cap = plans[0]["section_caption"]
        climax_cap = plans[1]["section_caption"]
        outro_cap = plans[3]["section_caption"]

        # Multi-section global arc must never leak into individual section captions
        for p in plans:
            self.assertNotIn("GLOBAL_ARC_SHOULD_NOT_LEAK_INTO_STAGES", p["section_caption"])
            self.assertIn("Guofeng wuxia cinematic orchestral", p["section_caption"])
            self.assertIn("wide concert hall reverb", p["section_caption"])

        # Intro focuses on solo guzheng without heavy taiko war drums
        self.assertIn("solo guzheng", intro_cap.lower())
        self.assertNotIn("thunderous taiko war drums", intro_cap.lower())
        self.assertIn("no drums", intro_cap.lower())

        # Climax brings in the full ensemble including rhythm
        self.assertIn("full ensemble peak energy", climax_cap.lower())
        self.assertIn("thunderous taiko war drums", climax_cap.lower())

        # Outro resolves gently without heavy drums
        self.assertIn("fade-out", outro_cap.lower())
        self.assertNotIn("thunderous taiko war drums", outro_cap.lower())


class TestSliceAbcForSection(unittest.TestCase):
    def test_multi_voice_section_slicing(self) -> None:
        sec0 = slice_abc_for_section(SAMPLE_MULTI_SECTION_ABC, 0)
        assert sec0 is not None
        self.assertIn("X:1", sec0)
        self.assertIn("M:4/4", sec0)
        self.assertIn("K:Dm", sec0)
        self.assertIn("% Intro", sec0)
        self.assertNotIn("% Verse", sec0)
        self.assertNotIn("% Chorus", sec0)
        self.assertNotIn("% Outro", sec0)
        self.assertTrue(sec0.endswith("|]"))
        # Both voices in Intro should close cleanly with |]
        self.assertEqual(sec0.count("|]"), 2)

        sec2 = slice_abc_for_section(SAMPLE_MULTI_SECTION_ABC, 2)
        assert sec2 is not None
        self.assertIn("% Chorus", sec2)
        self.assertNotIn("% Intro", sec2)
        self.assertNotIn("% Verse", sec2)
        self.assertNotIn("% Outro", sec2)
        self.assertIn('"F"f4 e4 d4 c4', sec2)
        self.assertTrue(sec2.endswith("|]"))

        self.assertIsNone(slice_abc_for_section(SAMPLE_MULTI_SECTION_ABC, 4))
        self.assertIsNone(slice_abc_for_section(SAMPLE_MULTI_SECTION_ABC, -1))

    def test_single_voice_and_invalid_abc(self) -> None:
        sec1 = slice_abc_for_section(SAMPLE_SINGLE_VOICE_ABC, 1)
        assert sec1 is not None
        self.assertIn("M:3/4", sec1)
        self.assertIn("K:Am", sec1)
        self.assertIn("% Climax", sec1)
        self.assertNotIn("% Intro", sec1)
        self.assertNotIn("% Outro", sec1)
        # Trailing || converted cleanly into |]
        self.assertTrue(sec1.endswith("|]"))
        self.assertNotIn("||", sec1)

        self.assertIsNone(slice_abc_for_section("", 0))
        self.assertIsNone(slice_abc_for_section("no key header here\nC4 D4 |", 0))

    def test_interleaved_generate_abc_skeleton_slicing_closes_each_voice_once(self) -> None:
        skel = generate_abc_skeleton({
            "title": "Interleaved Multi-System",
            "bpm": 120,
            "keyscale": "D minor",
            "timesignature": 4,
            "duration": 96.0,
            "stages": [
                {"tag": "Intro", "enabled": True},
                {"tag": "Verse 1", "enabled": True},
                {"tag": "Chorus 1", "enabled": True},
                {"tag": "Interlude", "enabled": True},
                {"tag": "Final Chorus", "enabled": True},
                {"tag": "Outro", "enabled": True},
            ],
        })
        full_abc = skel["score_abc"]
        sections = skel["sections"]
        # Ensure at least one section spans multiple 4-bar systems (>4 bars)
        self.assertTrue(any(sec["bar_count"] > 4 for sec in sections))

        for idx, sec in enumerate(sections):
            sliced = slice_abc_for_section(full_abc, idx)
            self.assertIsNotNone(sliced, f"Missing slice for section {idx}")
            assert sliced is not None
            # Exactly one closing |] per voice (Vocal + Ins = 2) and zero mid-section |]
            self.assertEqual(sliced.count("|]"), 2, f"Unexpected |] count in slice {idx}:\n{sliced}")
            # Verify no non-final line of a voice has |]
            voice_lines: dict[str, list[str]] = {"Vocal": [], "Ins": []}
            for ln in sliced.splitlines():
                if ln.startswith("[V: Vocal]"):
                    voice_lines["Vocal"].append(ln)
                elif ln.startswith("[V: Ins]"):
                    voice_lines["Ins"].append(ln)
            for vname, vlines in voice_lines.items():
                self.assertGreaterEqual(len(vlines), 1)
                for mid in vlines[:-1]:
                    self.assertNotIn("|]", mid, f"Premature |] in {vname} slice {idx}: {mid}")
                self.assertTrue(vlines[-1].rstrip().endswith("|]"))
            ok, errs = validate_abc_bar_ticks(sliced)
            self.assertTrue(ok, f"Slice {idx} failed bar ticks: {errs}")
            self.assertEqual(_estimate_abc_score_bars(sliced), sec["bar_count"])


class TestStitchAudioSegments(unittest.TestCase):
    def test_exact_duration_no_clip_and_smooth_vs_jarring_seam(self) -> None:
        sr = 44100
        xfade = 0.5
        target_dur = 3.0
        seg_dur = target_dur + xfade + 0.5  # 4.0s rendered per segment

        with tempfile.TemporaryDirectory(prefix="test-seg-stitch-") as tmp:
            root = Path(tmp)

            # Case 1: Continuous phase-aligned 440 Hz tone across 3 segments
            continuous_paths: list[Path] = []
            stage_plans: list[dict[str, Any]] = []
            for i in range(3):
                # Phase at start of segment i (time = i * target_dur) so tone is continuous at seams
                phase = 2.0 * math.pi * 440.0 * (i * target_dur)
                p = _write_stereo_sine_wav(
                    root / f"cont_{i}.wav",
                    duration_seconds=seg_dur,
                    freq_hz=440.0,
                    amplitude=0.22,
                    sample_rate=sr,
                    phase_offset=phase,
                )
                continuous_paths.append(p)
                stage_plans.append({
                    "tag": f"Stage {i + 1}",
                    "target_seconds": target_dur,
                    "target_gain_db": 0.0,
                })

            out_smooth = root / "stitched_smooth.wav"
            res_smooth = stitch_audio_segments(
                continuous_paths,
                stage_plans,
                out_smooth,
                crossfade_seconds=xfade,
                sample_rate=sr,
                audio_format="wav",
            )
            self.assertTrue(out_smooth.is_file())
            self.assertAlmostEqual(res_smooth["total_duration_seconds"], 9.0, places=2)
            self.assertLessEqual(res_smooth["peak_linear"], 0.99)
            self.assertEqual(len(res_smooth["seams"]), 2)

            # Verify decoded samples contain no NaN/Inf and stay within [-0.99, 0.99]
            decoded = _decode_wav_stdlib_stereo_f32(out_smooth, sr)
            assert decoded is not None
            self.assertTrue(all(math.isfinite(x) for x in decoded))
            self.assertLessEqual(max(abs(x) for x in decoded), 0.99)

            for seam in res_smooth["seams"]:
                self.assertGreaterEqual(seam["seam_smoothness_score"], 90.0)
                self.assertLess(seam["spectral_jump"], 0.05)
                self.assertLess(seam["loudness_jump_db"], 0.5)

            # Case 2: Jarring timbre + level jump (220 Hz quiet -> 3520 Hz loud)
            jarring_paths = [
                _write_stereo_sine_wav(
                    root / "jar_0.wav",
                    duration_seconds=seg_dur,
                    freq_hz=220.0,
                    amplitude=0.05,
                    sample_rate=sr,
                ),
                _write_stereo_sine_wav(
                    root / "jar_1.wav",
                    duration_seconds=seg_dur,
                    freq_hz=3520.0,
                    amplitude=0.85,
                    sample_rate=sr,
                ),
            ]
            jarring_plans = [
                {"tag": "Intro", "target_seconds": target_dur, "target_gain_db": -2.0},
                {"tag": "Climax", "target_seconds": target_dur, "target_gain_db": 1.5},
            ]
            out_jarring = root / "stitched_jarring.wav"
            res_jarring = stitch_audio_segments(
                jarring_paths,
                jarring_plans,
                out_jarring,
                crossfade_seconds=xfade,
                sample_rate=sr,
                audio_format="wav",
            )
            self.assertAlmostEqual(res_jarring["total_duration_seconds"], 6.0, places=2)
            self.assertLessEqual(res_jarring["peak_linear"], 0.99)
            self.assertEqual(len(res_jarring["seams"]), 1)

            jar_seam = res_jarring["seams"][0]
            self.assertGreater(jar_seam["spectral_jump"], 0.5)
            self.assertLess(
                jar_seam["seam_smoothness_score"],
                res_smooth["min_seam_smoothness"] - 30.0,
            )

    def test_soft_limiter_clamps_hot_input_without_clipping(self) -> None:
        sr = 44100
        with tempfile.TemporaryDirectory(prefix="test-seg-limit-") as tmp:
            root = Path(tmp)
            p0 = _write_stereo_sine_wav(root / "hot0.wav", duration_seconds=3.0, freq_hz=440.0, amplitude=0.98, sample_rate=sr)
            p1 = _write_stereo_sine_wav(root / "hot1.wav", duration_seconds=3.0, freq_hz=440.0, amplitude=0.98, sample_rate=sr)
            out = root / "hot_out.wav"
            res = stitch_audio_segments(
                [p0, p1],
                [
                    {"tag": "A", "target_seconds": 2.0, "target_gain_db": 1.5},
                    {"tag": "B", "target_seconds": 2.0, "target_gain_db": 1.5},
                ],
                out,
                crossfade_seconds=0.4,
                sample_rate=sr,
                audio_format="wav",
            )
            self.assertLessEqual(res["peak_linear"], 0.99)
            self.assertAlmostEqual(res["total_duration_seconds"], 4.0, places=2)

    def test_one_frame_crossfade_clamped_and_no_leftover_tmp_wav(self) -> None:
        sr = 10000
        with tempfile.TemporaryDirectory(prefix="test-seg-1frame-") as tmp:
            root = Path(tmp)
            p0 = _write_stereo_sine_wav(root / "a.wav", duration_seconds=2.0, freq_hz=250.0, sample_rate=sr)
            p1 = _write_stereo_sine_wav(root / "b.wav", duration_seconds=2.0, freq_hz=250.0, sample_rate=sr)
            out = root / "clamped.wav"
            # 1-frame crossfade request (1 / sr seconds) must clamp to 0 instead of dropping frame 0
            res = stitch_audio_segments(
                [p0, p1],
                [
                    {"tag": "Intro", "target_seconds": 1.0, "target_gain_db": 0.0},
                    {"tag": "Outro", "target_seconds": 1.0, "target_gain_db": 0.0},
                ],
                out,
                crossfade_seconds=1.0 / sr,
                sample_rate=sr,
                audio_format="wav",
            )
            self.assertTrue(out.is_file())
            self.assertEqual(res["total_frames"], 20000)
            self.assertEqual(res["seams"][0]["crossfade_seconds"], 0.0)
            self.assertEqual(list(root.glob("*.tmp.wav")), [])


class _MockAceMusicManager:
    """Deterministic mock matching AceMusicManager.generate() for offline segmented tests."""

    def __init__(self, *, sample_rate: int = 44100) -> None:
        self.calls: list[dict[str, Any]] = []
        self.sample_rate = sample_rate

    def generate(
        self,
        caption: str,
        output_path: Path,
        **kwargs: Any,
    ) -> GenerationResult:
        idx = len(self.calls)
        record = {"caption": caption, "output_path": Path(output_path), **kwargs}
        self.calls.append(record)

        out = Path(output_path)
        dur = float(kwargs.get("duration") or 12.0)
        # Render slightly shorter real-time fixture only when needed, always >= target + crossfade
        freq = 330.0 + idx * 55.0
        _write_stereo_sine_wav(
            out,
            duration_seconds=dur,
            freq_hz=freq,
            right_freq_hz=freq * 1.005,
            amplitude=0.22,
            sample_rate=self.sample_rate,
        )
        return GenerationResult(
            session_id=f"mock-sess-{idx + 1}",
            output_path=out,
            audio_format=str(kwargs.get("audio_format") or "wav"),
            elapsed_seconds=0.1,
            duration_seconds=dur,
            seed=kwargs.get("seed"),
            caption=caption,
            plan={
                "bpm": kwargs.get("bpm"),
                "keyscale": kwargs.get("keyscale"),
                "timesignature": f"{kwargs.get('timesignature', 4)}/4",
                "duration": dur,
                "caption": caption,
            },
            score_abc=kwargs.get("score"),
        )


class TestGenerateSegmentedTrack(unittest.TestCase):
    def _sample_composition(self) -> dict[str, Any]:
        return {
            "id": "guofeng-test",
            "name": {"en": "Wuxia Dawn", "zh-CN": "武侠破晓"},
            "styleEn": "Guofeng cinematic orchestral",
            "style": {"en": "Guofeng cinematic orchestral"},
            "bpm": 120,
            "keyscale": "D minor",
            "timesignature": 4,
            "duration": 16.0,
            "instrumental": True,
            "globalBlocks": [
                {"kind": "instrument", "role": "lead", "value": "guzheng", "enabled": True},
                {"kind": "instrument", "role": "rhythm", "value": "taiko drums", "enabled": True},
                {"kind": "mixing", "value": "wide hall reverb", "enabled": True},
            ],
            "instruments": {"lead": ["guzheng"], "rhythm": ["taiko drums"]},
            "mixing_post": ["wide hall reverb"],
            "stages": [
                {"id": "s1", "tag": "Intro", "enabled": True, "blocks": [], "customCue": "solo guzheng"},
                {"id": "s2", "tag": "Verse", "enabled": True, "blocks": [], "customCue": "steady pulse"},
                {"id": "s3", "tag": "Chorus", "enabled": True, "blocks": [], "customCue": "heroic peak"},
                {"id": "s4", "tag": "Outro", "enabled": True, "blocks": [], "customCue": "soft resolve"},
            ],
        }

    def test_independent_mode_payloads_stitch_and_metadata(self) -> None:
        comp = self._sample_composition()
        mgr = _MockAceMusicManager(sample_rate=22050)
        progress_msgs: list[str] = []

        with tempfile.TemporaryDirectory(prefix="test-seg-indep-") as tmp:
            out_path = Path(tmp) / "wuxia_indep.wav"
            meta = generate_segmented_track(
                mgr,  # type: ignore[arg-type]
                comp,
                out_path,
                mode="independent",
                seed=100,
                crossfade_seconds=0.5,
                sampler="midpoint",
                steps=16,
                audio_format="wav",
                progress_cb=progress_msgs.append,
                sample_rate=22050,
            )

            self.assertEqual(len(mgr.calls), 4)
            for idx, call in enumerate(mgr.calls):
                self.assertEqual(call["bpm"], 120)
                self.assertEqual(call["keyscale"], "D minor")
                self.assertEqual(call["timesignature"], 4)
                self.assertEqual(call["seed"], 100 + idx * 17)
                self.assertFalse(call["abc"])
                self.assertNotIn("score", call)
                self.assertEqual(call["plan_caption"], call["caption"])
                self.assertTrue(call["plan_caption_prompt"])
                self.assertEqual(call["sampler"], "midpoint")
                self.assertEqual(call["steps"], 16)
                self.assertGreaterEqual(call["duration"], 12.0)

            self.assertTrue(out_path.is_file())
            meta_file = out_path.with_suffix(".meta.json")
            self.assertTrue(meta_file.is_file())
            loaded_meta = json.loads(meta_file.read_text(encoding="utf-8"))

            self.assertEqual(meta["mode"], "independent")
            self.assertEqual(loaded_meta["mode"], "independent")
            self.assertEqual(len(loaded_meta["stage_plans"]), 4)
            self.assertEqual(len(loaded_meta["segment_files"]), 4)
            self.assertEqual(len(loaded_meta["seam_metrics"]["seams"]), 3)
            self.assertAlmostEqual(loaded_meta["total_duration_seconds"], 16.0, places=2)
            self.assertGreater(len(progress_msgs), 0)

            # Verify .meta.json compatibility with evaluate_track()
            eval_res = evaluate_track(comp, out_path, loaded_meta)
            self.assertEqual(eval_res["planned"]["bpm"], 120)
            self.assertEqual(eval_res["planned"]["keyscale"], "D minor")
            self.assertGreater(eval_res["total_score"], 70.0)

    def test_score_guided_mode_slices_abc_and_sets_abc_true(self) -> None:
        comp = self._sample_composition()
        mgr = _MockAceMusicManager(sample_rate=22050)

        with tempfile.TemporaryDirectory(prefix="test-seg-abc-") as tmp:
            out_path = Path(tmp) / "wuxia_guided.wav"
            meta = generate_segmented_track(
                mgr,  # type: ignore[arg-type]
                comp,
                out_path,
                mode="score_guided",
                seed=500,
                crossfade_seconds=0.4,
                audio_format="wav",
                full_abc_skeleton=SAMPLE_MULTI_SECTION_ABC,
                sample_rate=22050,
            )

            self.assertEqual(len(mgr.calls), 4)
            expected_sections = ["% Intro", "% Verse", "% Chorus", "% Outro"]
            for idx, (call, marker) in enumerate(zip(mgr.calls, expected_sections)):
                self.assertEqual(call["bpm"], 120)
                self.assertEqual(call["keyscale"], "D minor")
                self.assertEqual(call["seed"], 500 + idx * 17)
                self.assertTrue(call["abc"])
                self.assertIn("score", call)
                self.assertIn("K:Dm", call["score"])
                self.assertIn(marker, call["score"])
                self.assertTrue(call["score"].endswith("|]"))
                # Verify stage_plans recorded the exact slice
                self.assertEqual(meta["stage_plans"][idx]["abc_slice"], call["score"])

            self.assertTrue(out_path.is_file())
            self.assertTrue(out_path.with_suffix(".meta.json").is_file())
            self.assertEqual(meta["mode"], "score_guided")
            self.assertIn("full_abc_skeleton", meta)

    def test_invalid_mode_raises_value_error(self) -> None:
        mgr = _MockAceMusicManager(sample_rate=22050)
        with tempfile.TemporaryDirectory(prefix="test-seg-bad-") as tmp:
            with self.assertRaises(ValueError):
                generate_segmented_track(
                    mgr,  # type: ignore[arg-type]
                    self._sample_composition(),
                    Path(tmp) / "bad.wav",
                    mode="unsupported_mode",
                )

    def test_decode_wav_fallback_when_ffmpeg_unavailable(self) -> None:
        sr = 22050
        with tempfile.TemporaryDirectory(prefix="test-seg-noffmpeg-") as tmp:
            root = Path(tmp)
            p0 = _write_stereo_sine_wav(root / "a.wav", duration_seconds=2.5, freq_hz=440.0, sample_rate=sr)
            p1 = _write_stereo_sine_wav(root / "b.wav", duration_seconds=2.5, freq_hz=440.0, sample_rate=sr)
            out = root / "out.wav"
            with mock.patch("tape_deck.segmented.shutil.which", return_value=None):
                res = stitch_audio_segments(
                    [p0, p1],
                    [
                        {"tag": "Intro", "target_seconds": 2.0, "target_gain_db": 0.0},
                        {"tag": "Outro", "target_seconds": 2.0, "target_gain_db": 0.0},
                    ],
                    out,
                    crossfade_seconds=0.4,
                    sample_rate=sr,
                    audio_format="wav",
                )
            self.assertTrue(out.is_file())
            self.assertAlmostEqual(res["total_duration_seconds"], 4.0, places=2)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required for MP3 encode test")
    def test_mp3_stitch_encoding_via_ffmpeg(self) -> None:
        sr = 22050
        with tempfile.TemporaryDirectory(prefix="test-seg-mp3-") as tmp:
            root = Path(tmp)
            p0 = _write_stereo_sine_wav(root / "a.wav", duration_seconds=2.5, freq_hz=440.0, sample_rate=sr)
            p1 = _write_stereo_sine_wav(root / "b.wav", duration_seconds=2.5, freq_hz=440.0, sample_rate=sr)
            out = root / "stitched.mp3"
            res = stitch_audio_segments(
                [p0, p1],
                [
                    {"tag": "Intro", "target_seconds": 2.0, "target_gain_db": -2.0},
                    {"tag": "Outro", "target_seconds": 2.0, "target_gain_db": -2.5},
                ],
                out,
                crossfade_seconds=0.4,
                sample_rate=sr,
                audio_format="mp3",
            )
            self.assertTrue(out.is_file())
            self.assertGreater(out.stat().st_size, 1024)
            self.assertEqual(res["audio_format"], "mp3")
            self.assertAlmostEqual(res["total_duration_seconds"], 4.0, places=2)

    def test_score_guided_lazy_abc_skeleton_fallback(self) -> None:
        comp = self._sample_composition()
        mgr = _MockAceMusicManager(sample_rate=22050)

        with tempfile.TemporaryDirectory(prefix="test-seg-lazyabc-") as tmp:
            out_path = Path(tmp) / "lazy_guided.wav"
            with mock.patch(
                "tape_deck.abc_skeleton.generate_abc_skeleton",
                return_value={"score_abc": SAMPLE_MULTI_SECTION_ABC},
            ):
                meta = generate_segmented_track(
                    mgr,  # type: ignore[arg-type]
                    comp,
                    out_path,
                    mode="score_guided",
                    seed=77,
                    crossfade_seconds=0.4,
                    audio_format="wav",
                    full_abc_skeleton=None,
                    sample_rate=22050,
                )
            self.assertEqual(len(mgr.calls), 4)
            self.assertTrue(all(call["abc"] for call in mgr.calls))
            self.assertTrue(all(call["score"].endswith("|]") for call in mgr.calls))
            self.assertEqual(meta["full_abc_skeleton"], SAMPLE_MULTI_SECTION_ABC.strip())

    def test_score_guided_real_skeleton_reconciles_bars_1_to_1_and_sanitizes_headers(self) -> None:
        comp = {
            "id": "real-skel-sync",
            "title": "Real Skeleton Sync",
            "styleEn": "Cinematic orchestral adventure",
            "bpm": 120,
            "keyscale": "D minor",
            "timesignature": 4,
            "duration": 64.0,
            "instrumental": True,
            "globalBlocks": [
                {"kind": "instrument", "role": "lead", "value": "solo violin", "enabled": True},
            ],
            "stages": [
                {"id": "s1", "tag": "Intro\n[hack]", "enabled": True, "blocks": [], "customCue": "solo </think> violin\nline2 <|im_end|>"},
                {"id": "s2", "tag": "Verse 1", "enabled": True, "blocks": [], "customCue": "steady motif"},
                {"id": "s3", "tag": "Pre-Chorus", "enabled": True, "blocks": [], "customCue": "rising tension"},
                {"id": "s4", "tag": "Chorus 1", "enabled": True, "blocks": [], "customCue": "soaring theme"},
                {"id": "s5", "tag": "Bridge", "enabled": True, "blocks": [], "customCue": "calm reflection"},
                {"id": "s6", "tag": "Outro", "enabled": True, "blocks": [], "customCue": "warm resolve"},
            ],
        }
        expected_skel = generate_abc_skeleton(comp)
        mgr = _MockAceMusicManager(sample_rate=16000)

        with tempfile.TemporaryDirectory(prefix="test-seg-realskel-") as tmp:
            out_path = Path(tmp) / "real_guided.wav"
            meta = generate_segmented_track(
                mgr,  # type: ignore[arg-type]
                comp,
                out_path,
                mode="score_guided",
                seed=321,
                crossfade_seconds=0.5,
                audio_format="wav",
                full_abc_skeleton=None,
                sample_rate=16000,
            )

            self.assertEqual(len(mgr.calls), 6)
            expected_total_bars = sum(sec["bar_count"] for sec in expected_skel["sections"])
            self.assertEqual(meta["plan"]["total_bars"], expected_total_bars)
            self.assertAlmostEqual(
                meta["total_duration_seconds"],
                expected_total_bars * 2.0,
                places=2,
            )
            for idx, (plan_row, skel_sec, call) in enumerate(
                zip(meta["stage_plans"], expected_skel["sections"], mgr.calls)
            ):
                self.assertEqual(plan_row["bar_count"], skel_sec["bar_count"], f"Stage {idx} bar_count mismatch")
                self.assertEqual(plan_row["start_bar"], skel_sec["start_bar"])
                self.assertAlmostEqual(plan_row["target_seconds"], skel_sec["bar_count"] * 2.0, places=3)
                self.assertEqual(_estimate_abc_score_bars(call["score"]), skel_sec["bar_count"])
                self.assertEqual(call["score"].count("|]"), 2)
                # Bracket headers must be strictly single-line sanitized and free of special markers
                self.assertRegex(call["lyrics"], r"^\[[^\]]+\]$")
                self.assertNotIn("</think>", call["lyrics"])
                self.assertNotIn("<|im_end|>", call["lyrics"])


if __name__ == "__main__":
    unittest.main()
