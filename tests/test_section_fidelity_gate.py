"""Regression tests for Rule 9: Section Structure Restoration & Fidelity Hard Gate."""

from __future__ import annotations

import io
import json
import math
import struct
import sys
import tempfile
import unittest
import wave
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from tape_deck.abc_skeleton import generate_abc_skeleton
from tape_deck.cli import main as cli_main
from tape_deck.musician import PRESET_BY_ID, preset_to_modular
from tape_deck.qa_gate import (
    evaluate_section_restoration,
    run_section_restoration_gate,
    run_static_hard_gate,
)


def _write_test_wav(path: Path, duration_s: float, sample_rate: int = 8000) -> Path:
    n = int(duration_s * sample_rate)
    samples = [int(8000 * math.sin(2 * math.pi * 440.0 * i / sample_rate)) for i in range(n)]
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack(f"<{n}h", *samples))
    return path


class Rule9SectionRestorationGateTests(unittest.TestCase):
    def test_all_73_music_presets_pass_section_restoration_gate(self) -> None:
        res = run_section_restoration_gate()
        self.assertTrue(res["passed"], f"Rule 9 gate failed: {res['errors']}")
        self.assertEqual(res["preset_count"], 75)
        self.assertEqual(res["passed_count"], 75)
        self.assertEqual(res["min_score"], 100.0)
        self.assertTrue(res["custom_cue_zxx_safe"])
        self.assertTrue(res["draft_lyrics_templates_ok"])
        self.assertTrue(res["score_transfer_roundtrip_ok"])

    def test_static_hard_gate_includes_check_6_section_restoration(self) -> None:
        res = run_static_hard_gate(ROOT)
        self.assertTrue(res["passed"], f"Static gate failed: {res['errors']}")
        check_ids = [c["id"] for c in res["checks"]]
        self.assertIn("section_restoration_fidelity_gate", check_ids)
        c6 = next(c for c in res["checks"] if c["id"] == "section_restoration_fidelity_gate")
        self.assertTrue(c6["passed"])
        self.assertEqual(c6["details"]["passed_count"], 75)
        self.assertTrue(c6["details"]["draft_lyrics_templates_ok"])
        self.assertTrue(c6["details"]["score_transfer_roundtrip_ok"])

    def test_rejects_collapsed_section_count_regression(self) -> None:
        # Mimics M0 baseline where a 6-section Wuxia recipe collapses to 3 ABC sections
        collapsed_abc = """X:1
T:Collapsed Wuxia
M:4/4
L:1/16
Q:1/4=118
V: Vocal clef=treble name="Vocal Melody" snm="Vocal"
V: Ins clef=treble name="Ins Melody" snm="Inst."
K:Dm
% intro
[V: Vocal] "Dm"z16 | "Dm"z16 | "C"z16 | "Dm"z16 |
[V: Ins] D8 A4 z4 | F8 z8 | G4 A4 C8 | D12 z4 |
% verse
[V: Vocal] "Dm"z16 | "C"z16 | "Bb"z16 | "A7"z16 |
[V: Ins] D4 F4 A4 G4 | G4 E4 C4 D4 | F4 G4 A4 F4 | E8 A4 z4 |
% outro
[V: Vocal] "Bb"z16 | "C"z16 | "Dm"z16 | "Dm"z16 |]
[V: Ins] F8 D8 | G8 C8 | D8 A8 | D16 |]
"""
        ev = evaluate_section_restoration(collapsed_abc, expected_section_count=6)
        self.assertFalse(ev["passed"])
        self.assertEqual(ev["actual_section_count"], 3)
        self.assertTrue(any("Section count mismatch" in i for i in ev["issues"]))

    def test_rejects_chord_only_empty_rest_v_ins_regression(self) -> None:
        # Mimics failed C1_chord_only ablation (V: Ins filled with z16 rests)
        chord_only_abc = """X:1
T:Empty Ins
M:4/4
L:1/16
Q:1/4=118
V: Vocal clef=treble name="Vocal Melody" snm="Vocal"
V: Ins clef=treble name="Ins Melody" snm="Inst."
K:Dm
% intro
[V: Vocal] "Dm"z16 | "Dm"z16 |
[V: Ins] z16 | z16 |
% outro
[V: Vocal] "C"z16 | "Dm"z16 |]
[V: Ins] z16 | z16 |]
"""
        ev = evaluate_section_restoration(chord_only_abc, expected_section_count=2)
        self.assertFalse(ev["passed"])
        self.assertTrue(any("Empty/rest-only V: Ins" in i for i in ev["issues"]))

    def test_rejects_non_native_section_markers_and_bad_ticks(self) -> None:
        bad_abc = """X:1
T:Non-Native Markers
M:4/4
L:1/16
Q:1/4=120
V: Vocal clef=treble name="Vocal Melody" snm="Vocal"
V: Ins clef=treble name="Ins Melody" snm="Inst."
K:Dm
% theme a
[V: Vocal] "Dm"z16 | "C"z12 |
[V: Ins] D4 F4 A4 G4 | G4 E4 C4 |
% bridge
[V: Vocal] "Gm"z16 | "Dm"z16 |]
[V: Ins] G8 F4 D4 | D16 |]
"""
        ev = evaluate_section_restoration(bad_abc, expected_section_count=2)
        self.assertFalse(ev["passed"])
        self.assertTrue(any("Non-native ABC section marker" in i for i in ev["issues"]))
        self.assertTrue(any("bar-tick mismatch" in i for i in ev["issues"]))

    def test_audio_duration_check_and_cli_check_sections(self) -> None:
        wuxia = PRESET_BY_ID["46-guofeng-wuxia-jianghu"]
        skel = generate_abc_skeleton(preset_to_modular(wuxia))

        with tempfile.TemporaryDirectory(prefix="tape-deck-r9-") as tmp:
            score_path = Path(tmp) / "wuxia.abc"
            score_path.write_text(skel["score_abc"], encoding="utf-8")
            good_wav = _write_test_wav(Path(tmp) / "good.wav", duration_s=88.0)
            short_wav = _write_test_wav(Path(tmp) / "short.wav", duration_s=25.0)

            ev_ok = evaluate_section_restoration(
                skel["score_abc"],
                expected_section_count=6,
                duration=90.0,
                bpm=118,
                timesignature=4,
                audio_path=good_wav,
            )
            self.assertTrue(ev_ok["passed"], ev_ok["issues"])
            self.assertEqual(ev_ok["score"], 100.0)

            ev_short = evaluate_section_restoration(
                skel["score_abc"],
                expected_section_count=6,
                duration=90.0,
                bpm=118,
                timesignature=4,
                audio_path=short_wav,
            )
            self.assertFalse(ev_short["passed"])
            self.assertTrue(any("Audio duration drift" in i for i in ev_short["issues"]))

            # CLI check-sections on single score + audio
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli_main([
                    "qa", "check-sections",
                    "--score-file", str(score_path),
                    "--expected-sections", "6",
                    "--duration", "90",
                    "--bpm", "118",
                    "--audio", str(good_wav),
                    "--json",
                ])
            self.assertEqual(rc, 0)
            parsed = json.loads(buf.getvalue())
            self.assertTrue(parsed["passed"])
            self.assertEqual(parsed["actual_section_count"], 6)

            # CLI check-sections across all 75 music recipes (61 top-level + 14 variants)
            buf_all = io.StringIO()
            with redirect_stdout(buf_all):
                rc_all = cli_main(["qa", "check-sections", "--json"])
            self.assertEqual(rc_all, 0)
            parsed_all = json.loads(buf_all.getvalue())
            self.assertTrue(parsed_all["passed"])
            self.assertEqual(parsed_all["passed_count"], 75)


if __name__ == "__main__":
    unittest.main()
