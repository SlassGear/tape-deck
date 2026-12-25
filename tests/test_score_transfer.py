"""Comprehensive unit tests for YuE2 / YuE2-Studio Vocal -> Ins ABC score transfer, RPC, and CLI."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tape_deck.client import AceMusicError
from tape_deck.score_transfer import (
    DEFAULT_INS_VOICE_HEADER,
    has_vocal_melody,
    transfer_vocal_to_ins,
)
from tape_deck.worker import StudioWorker


YUE2_VECTOR_ABC = """X:1
T:YuE2 Studio Vector
M:4/4
L:1/16
Q:1/4=120
V: Vocal clef=treble name="Vocal Melody" snm="Vocal"
V: Ins clef=treble name="Ins Melody" snm="Inst."
K:C
% verse
V: Vocal
"C"z8C8|"G"D16|
V: Ins
G,16|Z|
"""


ACE_L32_FULL_ABC = """X:1
T:ACE Music L1/32 Test
M:4/4
L:1/32
Q:1/4=96
V: Vocal clef=treble name="Vocal Melody" snm="Vocal"
V: Ins clef=treble name="Ins Melody" snm="Inst."
K:Dm
% intro
V: Vocal
"Dm"z32|"A7"z32|
V: Ins
D8F8A8d8|^C8E8A8G8|

% verse
V: Vocal
"Dm7"d16"G7"g16|"Bb"A16-A4_B4c'8|
w: sha-dow in the night falls soft-ly
$ lyric note comment
V: Ins
D,16z16|G,8z24|

% chorus
M:3/4
V: Vocal
"Gm"^F8G8_B8|"A7"A24|
w: rise a-bove the storm
V: Ins
Z|E,8A,8^C8|
"""


class ScoreTransferCoreTests(unittest.TestCase):
    def test_yue2_studio_exact_vector(self) -> None:
        self.assertTrue(has_vocal_melody(YUE2_VECTOR_ABC))
        res = transfer_vocal_to_ins(YUE2_VECTOR_ABC, overlap="vocal")

        self.assertEqual(res["moved"], 2)
        self.assertEqual(res["trimmed"], 1)
        self.assertEqual(res["dropped"], 0)
        self.assertEqual(res["chords_kept"], 2)
        self.assertEqual(res["vocal_notes_before"], 2)
        self.assertEqual(res["sections"], ["verse"])
        self.assertFalse(res["already_instrumental"])

        out = res["abc"]
        self.assertFalse(has_vocal_melody(out))
        self.assertIn('"C"z16|"G"z16|', out)
        self.assertIn("G,8C8|D16|", out)

        # Idempotent when run a second time on the already-instrumental output
        res2 = transfer_vocal_to_ins(out)
        self.assertTrue(res2["already_instrumental"])
        self.assertEqual(res2["moved"], 0)
        self.assertEqual(res2["trimmed"], 0)
        self.assertEqual(res2["dropped"], 0)
        self.assertEqual(res2["chords_kept"], 2)

    def test_ace_music_l32_accidentals_octaves_ties_multichords_lyrics_and_3_4_meter(self) -> None:
        self.assertTrue(has_vocal_melody(ACE_L32_FULL_ABC))
        res = transfer_vocal_to_ins(ACE_L32_FULL_ABC)

        self.assertFalse(res["already_instrumental"])
        self.assertEqual(res["sections"], ["intro", "verse", "chorus"])
        # Vocal notes: verse bar1 (d16, g16 = 2) + verse bar2 (A16-, A4, _B4, c'8 = 4)
        # + chorus bar1 (^F8, G8, _B8 = 3) + chorus bar2 (A24 = 1) => 10
        self.assertEqual(res["vocal_notes_before"], 10)
        self.assertEqual(res["moved"], 10)
        # Overlaps: verse bar1 D,16 dropped (1); verse bar2 G,8 dropped (1);
        # chorus bar2 E,8, A,8, ^C8 all covered by A24 => 3 dropped => total 5 dropped
        self.assertEqual(res["dropped"], 5)
        self.assertEqual(res["trimmed"], 0)
        # Chords kept: Dm, A7, Dm7, G7, Bb, Gm, A7 => 7
        self.assertEqual(res["chords_kept"], 7)

        out = res["abc"]
        self.assertFalse(has_vocal_melody(out))
        # Lyrics stripped from V: Vocal
        self.assertNotIn("w:", out)
        self.assertNotIn("$ lyric note comment", out)
        # Section comments preserved
        self.assertIn("% intro", out)
        self.assertIn("% verse", out)
        self.assertIn("% chorus", out)
        # Intro V: Ins notes untouched
        self.assertIn("D8F8A8d8|^C8E8A8G8|", out)
        # Multi-chord offsets preserved on V: Vocal (L:1/32 4/4 => 32 ticks)
        self.assertIn('"Dm7"z16"G7"z16|"Bb"z32|', out)
        # Ties, accidentals, octaves preserved on V: Ins
        self.assertIn("d16g16|A16-A4_B4c'8|", out)
        # 3/4 section (L:1/32 => 24 ticks per bar)
        self.assertIn('"Gm"z24|"A7"z24|', out)
        self.assertIn("^F8G8_B8|A24|", out)

    def test_overlap_split_trim_and_error_mode(self) -> None:
        # Ins note G,16 split around Vocal C8 in the middle [4, 12) -> G,4C8G,4
        split_abc = (
            "X:1\nM:4/4\nL:1/16\n"
            'V: Vocal clef=treble\nV: Ins clef=treble\nK:C\n'
            'V: Vocal\n"C"z4C8z4|\n'
            "V: Ins\nG,16|\n"
        )
        res = transfer_vocal_to_ins(split_abc, overlap="vocal")
        self.assertEqual(res["moved"], 1)
        self.assertEqual(res["trimmed"], 1)
        self.assertEqual(res["dropped"], 0)
        self.assertIn("G,4C8G,4|", res["abc"])
        self.assertIn('"C"z16|', res["abc"])

        # Same score with overlap="error" must raise ValueError
        with self.assertRaises(ValueError):
            transfer_vocal_to_ins(split_abc, overlap="error")

        # Non-overlapping Vocal & Ins succeeds cleanly with overlap="error"
        clean_abc = (
            "X:1\nM:4/4\nL:1/16\n"
            "V: Vocal\nV: Ins\nK:C\n"
            'V: Vocal\n"C"z8E8|\n'
            "V: Ins\nC8z8|\n"
        )
        res_clean = transfer_vocal_to_ins(clean_abc, overlap="error")
        self.assertEqual(res_clean["moved"], 1)
        self.assertEqual(res_clean["trimmed"], 0)
        self.assertEqual(res_clean["dropped"], 0)
        self.assertIn("C8E8|", res_clean["abc"])

    def test_already_instrumental_preserves_abc_and_strips_stray_lyrics(self) -> None:
        inst_abc = (
            "X:1\nT:Pure Inst\nM:4/4\nL:1/16\n"
            'V: Vocal clef=treble name="Vocal Melody" snm="Vocal"\n'
            'V: Ins clef=treble name="Ins Melody" snm="Inst."\n'
            "K:G\n"
            "% theme\n"
            "V: Vocal\n"
            '"G"z16|"D"z16|\n'
            "w: stray lyric\n"
            "V: Ins\n"
            "G4B4d4g4|f4d4A4D4|\n"
        )
        self.assertFalse(has_vocal_melody(inst_abc))
        res = transfer_vocal_to_ins(inst_abc)
        self.assertTrue(res["already_instrumental"])
        self.assertEqual(res["moved"], 0)
        self.assertEqual(res["trimmed"], 0)
        self.assertEqual(res["dropped"], 0)
        self.assertEqual(res["vocal_notes_before"], 0)
        self.assertEqual(res["chords_kept"], 2)
        self.assertEqual(res["sections"], ["theme"])
        self.assertNotIn("w: stray lyric", res["abc"])
        self.assertIn("G4B4d4g4|f4d4A4D4|", res["abc"])

    def test_missing_ins_header_unpaired_vocal_multibar_rest_tuplets_and_extra_voice(self) -> None:
        # Missing V: Ins header, unpaired V: Vocal, inline [V:] + tuplets + fractions + extra V: Bass
        unpaired_abc = (
            "X:1\nT:Unpaired\nM:4/4\nL:1/16\n"
            'V: Vocal clef=treble name="Vocal Melody" snm="Vocal"\n'
            "V: Bass clef=bass\n"
            "K:C\n"
            "% bridge\n"
            'V: Vocal\n"Am"(3A2c2e2 a4 z8|"F"f3/2e/2 d14|\n'
            "V: Bass\nA,,16|F,,16|\n"
        )
        res = transfer_vocal_to_ins(unpaired_abc)
        out = res["abc"]
        self.assertIn(DEFAULT_INS_VOICE_HEADER, out)
        # Inserted before K:C
        self.assertLess(out.index(DEFAULT_INS_VOICE_HEADER), out.index("K:C"))
        self.assertFalse(has_vocal_melody(out))
        self.assertIn("V: Ins\n", out)
        # Exact rational durations: (3A2c2e2 = 4/3 each (sum=4) + a4 (sum=8) + z8 (sum=16)
        self.assertIn("A4/3c4/3e4/3a4z8|", out)
        self.assertIn("f3/2e/2d14|", out)
        # Extra voice V: Bass preserved verbatim
        self.assertIn("V: Bass\nA,,16|F,,16|", out)

        # Inline voice tags + Z2 multi-bar rest alignment
        inline_abc = (
            "X:1\nM:4/4\nL:1/16\nK:C\n"
            '[V: Vocal] "C"C16 | "G"D16 | "Am"E16 |]\n'
            "[V: Ins] Z2 | A,8 z8 |]\n"
        )
        res_in = transfer_vocal_to_ins(inline_abc)
        self.assertFalse(has_vocal_melody(res_in["abc"]))
        self.assertEqual(res_in["moved"], 3)
        self.assertEqual(res_in["dropped"], 1)
        self.assertIn('[V: Vocal] "C"z16|"G"z16|"Am"z16|]', res_in["abc"])
        self.assertIn("[V: Ins] C16|D16|E16|]", res_in["abc"])

    def test_validation_errors(self) -> None:
        with self.assertRaises(ValueError):
            transfer_vocal_to_ins("")
        with self.assertRaises(ValueError):
            transfer_vocal_to_ins("   \n  ")
        with self.assertRaises(ValueError):
            transfer_vocal_to_ins(YUE2_VECTOR_ABC, overlap="invalid")

    def test_p0_mid_voice_directives_engine_score_format(self) -> None:
        # Modeled directly on desktop/tests/fixtures/engine-score.abc (V: Vocal\nM:...\n...)
        engine_vocal_abc = (
            "X:1\n"
            "T:Engine Score With Vocal\n"
            "M:4/4\n"
            "L:1/32\n"
            "Q:1/4=80\n"
            'V: Vocal clef=treble name="Vocal Melody" snm="Vocal"\n'
            'V: Ins clef=treble name="Ins Melody" snm="Inst."\n'
            "K:Am\n"
            "% intro\n"
            "V: Vocal\n"
            'M:1/4\n'
            '"Esus4"e8|\n'
            "V: Ins\n"
            "M:1/4\n"
            "B8|\n"
            "% verse\n"
            "V: Vocal\n"
            "M:4/4\n"
            '"Am"a16 c\'16|\n'
            "w: hel-lo\n"
            "V: Ins\n"
            "M:4/4\n"
            "A,16 E16|\n"
            "% bridge\n"
            "V: Vocal\n"
            "M:9/8\n"
            '"Bm7b5"d\'16 "E7"b20|\n'
            "V: Ins\n"
            "M:9/8\n"
            "Z|\n"
        )
        self.assertTrue(has_vocal_melody(engine_vocal_abc))
        res = transfer_vocal_to_ins(engine_vocal_abc)
        out = res["abc"]
        self.assertFalse(has_vocal_melody(out))
        self.assertEqual(res["moved"], 5)
        self.assertEqual(res["dropped"], 3)
        self.assertEqual(res["chords_kept"], 4)
        self.assertNotIn("w: hel-lo", out)
        # Leading M: directives preserved verbatim right after V: Vocal and V: Ins
        self.assertIn('V: Vocal\nM:1/4\n"Esus4"z8|\nV: Ins\nM:1/4\ne8|', out)
        self.assertIn('V: Vocal\nM:4/4\n"Am"z32|\nV: Ins\nM:4/4\na16c\'16|', out)
        self.assertIn('V: Vocal\nM:9/8\n"Bm7b5"z16"E7"z20|\nV: Ins\nM:9/8\nd\'16b20|', out)

        # Also check real desktop fixture stays verbatim & already_instrumental=True
        fixture_path = ROOT / "desktop" / "tests" / "fixtures" / "engine-score.abc"
        if fixture_path.is_file():
            raw_fixture = fixture_path.read_text(encoding="utf-8")
            self.assertFalse(has_vocal_melody(raw_fixture))
            res_fix = transfer_vocal_to_ins(raw_fixture)
            self.assertTrue(res_fix["already_instrumental"])
            self.assertEqual(res_fix["abc"], raw_fixture)

        # Mid-block M:/L:/Q:/K: after music_lines preserves active_voice and strips following lyrics
        mid_block_abc = (
            "X:1\nM:4/4\nL:1/16\nK:C\n"
            "V: Vocal\n"
            '"C"C16|\n'
            "M:3/4\n"
            '"G"D12|\n'
            "w: mid-block lyr-ic\n"
            "$ mid-block dollar\n"
            "V: Ins\n"
            "Z|\n"
            "M:3/4\n"
            "F12|\n"
        )
        self.assertTrue(has_vocal_melody(mid_block_abc))
        res_mid = transfer_vocal_to_ins(mid_block_abc)
        out_mid = res_mid["abc"]
        self.assertFalse(has_vocal_melody(out_mid))
        self.assertNotIn("w: mid-block", out_mid)
        self.assertNotIn("$ mid-block", out_mid)
        self.assertIn('V: Vocal\n"C"z16|\nM:3/4\n"G"z12|', out_mid)
        self.assertIn("V: Ins\nC16|\nM:3/4\nD12|", out_mid)

    def test_p0_volta_endings_without_closing_bracket(self) -> None:
        volta_abc = (
            "X:1\nM:4/4\nL:1/16\n"
            "V: Vocal\nV: Ins\nK:C\n"
            "V: Vocal\n"
            '|[1 "G"D16 :|[2 "Am"E16 |]\n'
            "V: Ins\n"
            "|[1 G,8 z8 :|[2 A,8 z8 |]\n"
        )
        self.assertTrue(has_vocal_melody(volta_abc))
        res = transfer_vocal_to_ins(volta_abc)
        out = res["abc"]
        self.assertFalse(has_vocal_melody(out))
        self.assertEqual(res["moved"], 2)
        self.assertEqual(res["dropped"], 2)
        self.assertEqual(res["chords_kept"], 2)
        self.assertIn('|[1"G"z16:|[2"Am"z16|]', out)
        self.assertIn("|[1D16:|[2E16|]", out)

        # Volta ending followed by a bracket chord in the same bar must not swallow chord bracket
        volta_chord_abc = (
            "X:1\nM:4/4\nL:1/16\n"
            "V: Vocal\nV: Ins\nK:C\n"
            "V: Vocal\n"
            '|[1 "C"z8 D8 :|[2 "Am"E16 |]\n'
            "V: Ins\n"
            "|[1 [C4E4G4] z12 :|[2 [A4c4e4] z12 |]\n"
        )
        res_vc = transfer_vocal_to_ins(volta_chord_abc)
        self.assertIn("|[1[CEG]4z4D8:|[2E16|]", res_vc["abc"])

    def test_p1_5a_bracket_chord_inner_durations(self) -> None:
        # [C4E4G4] has duration 4 ticks (not 1); Vocal overlaps [2, 16) -> Ins trimmed to [CEG]2
        chord_dur_abc = (
            "X:1\nM:4/4\nL:1/16\n"
            "V: Vocal\nV: Ins\nK:C\n"
            "V: Vocal\n"
            '"C"z2 G14|\n'
            "V: Ins\n"
            "[C4E4G4] [F2A2c2]2 z8|\n"
        )
        res = transfer_vocal_to_ins(chord_dur_abc)
        self.assertEqual(res["moved"], 1)
        self.assertEqual(res["trimmed"], 1)
        self.assertEqual(res["dropped"], 1)
        # Trimmed [C4E4G4] emits [CEG]2 (NOT [C4E4G4]2)
        self.assertIn("[CEG]2G14|", res["abc"])
        self.assertNotIn("[C4E4G4]", res["abc"])

        # Untrimmed bracket chord with inner*outer duration [C2E2G2]2 = 4 ticks
        chord_outer_abc = (
            "X:1\nM:4/4\nL:1/16\n"
            "V: Vocal\nV: Ins\nK:C\n"
            "V: Vocal\n"
            '"C"[C2E2G2]2 z12|\n'
            "V: Ins\n"
            "z4 D12|\n"
        )
        res_outer = transfer_vocal_to_ins(chord_outer_abc)
        self.assertEqual(res_outer["trimmed"], 0)
        self.assertEqual(res_outer["dropped"], 0)
        self.assertIn("[CEG]4D12|", res_outer["abc"])

    def test_p1_5b_inline_fields_preserved_and_update_timing(self) -> None:
        inline_fields_abc = (
            "X:1\nM:4/4\nL:1/16\n"
            "V: Vocal\nV: Ins\nK:C\n"
            "V: Vocal\n"
            '"C"C16 | [M:3/4][K:D] "D"F12 | [L:1/8] "A"E6 |\n'
            "V: Ins\n"
            "Z | [M:3/4][K:D] Z | [L:1/8] Z |\n"
        )
        res = transfer_vocal_to_ins(inline_fields_abc)
        out = res["abc"]
        self.assertFalse(has_vocal_melody(out))
        self.assertEqual(res["moved"], 3)
        self.assertIn('"C"z16|[M:3/4][K:D]"D"z12|[L:1/8]"A"z6|', out)
        self.assertIn("C16|[M:3/4][K:D]F12|[L:1/8]E6|", out)

        # Mid-bar [L:1/8] scales subsequent durations inside the same bar
        midbar_l_abc = (
            "X:1\nM:4/4\nL:1/16\n"
            "V: Vocal\nV: Ins\nK:C\n"
            "V: Vocal\n"
            '"C"C8 [L:1/8] "G"D4 |\n'
            "V: Ins\n"
            "z8 [L:1/8] z4 |\n"
        )
        res_ml = transfer_vocal_to_ins(midbar_l_abc)
        self.assertIn('"C"z8[L:1/8]"G"z4|', res_ml["abc"])
        self.assertIn("C8[L:1/8]D4|", res_ml["abc"])

    def test_p1_5c_lyric_continuation_lines(self) -> None:
        lyric_cont_abc = (
            "X:1\nM:4/4\nL:1/16\n"
            "V: Vocal\nV: Ins\nV: Backing\nK:C\n"
            "V: Vocal\n"
            '"C"C8 D8|"G"E16|\n'
            "w: A B C D\n"
            "+: E F G A\n"
            "+: more con-tin-ued words\n"
            "V: Ins\n"
            "Z|Z|\n"
            "V: Backing\n"
            "G,16|G,16|\n"
            "w: ooh aah\n"
            "+: keep backing cont\n"
        )
        res = transfer_vocal_to_ins(lyric_cont_abc)
        out = res["abc"]
        # Only C8, D8, E16 moved (NOT A/B/C/D/E/F/G/A from w:/+:)
        self.assertEqual(res["vocal_notes_before"], 3)
        self.assertEqual(res["moved"], 3)
        self.assertNotIn("+: E F G A", out)
        self.assertNotIn("+: more con-tin-ued words", out)
        # Non-vocal voice w:/+: preserved verbatim
        self.assertIn("w: ooh aah\n+: keep backing cont", out)

    def test_p1_5d_multiple_inline_voices_on_one_line(self) -> None:
        multi_inline_abc = (
            "X:1\nM:4/4\nL:1/16\nK:C\n"
            '[V: Vocal] "C"C16 | [V: Ins] z16 | [V: Bass] C,,16 |\n'
        )
        self.assertTrue(has_vocal_melody(multi_inline_abc))
        res = transfer_vocal_to_ins(multi_inline_abc)
        out = res["abc"]
        self.assertFalse(has_vocal_melody(out))
        self.assertEqual(res["moved"], 1)
        self.assertEqual(res["chords_kept"], 1)
        self.assertIn('[V: Vocal] "C"z16|', out)
        self.assertIn("[V: Ins] C16|", out)
        self.assertIn("[V: Bass] C,,16 |", out)
        # Must NOT duplicate [V: Ins]
        self.assertEqual(out.count("[V: Ins]"), 1)

    def test_p1_5e_comment_between_vocal_and_ins(self) -> None:
        comment_between_abc = (
            "X:1\nM:4/4\nL:1/16\n"
            "V: Vocal\nV: Ins\nK:C\n"
            "% verse\n"
            "V: Vocal\n"
            '"C"z8 C8|\n'
            "% instrumental accompaniment below\n"
            "%%MIDI program 40\n"
            "V: Ins\n"
            "G,16|\n"
        )
        res = transfer_vocal_to_ins(comment_between_abc)
        out = res["abc"]
        self.assertEqual(res["moved"], 1)
        self.assertEqual(res["trimmed"], 1)
        # No duplicated V: Ins block in body; explanatory comments preserved in place
        body_out = out.split("K:C\n", 1)[1]
        self.assertEqual(body_out.count("V: Ins\n"), 1)
        self.assertIn("% instrumental accompaniment below\n%%MIDI program 40\nV: Ins\nG,8C8|", body_out)
        self.assertEqual(res["sections"], ["verse"])

        # True section comment between unpaired V: Vocal and next section's V: Ins must NOT merge across sections
        cross_section_abc = (
            "X:1\nM:4/4\nL:1/16\n"
            "V: Vocal\nV: Ins\nK:C\n"
            "% verse\n"
            "V: Vocal\n"
            '"C"C16|\n'
            "% outro\n"
            "V: Ins\n"
            "G,16|\n"
        )
        res_cs = transfer_vocal_to_ins(cross_section_abc)
        self.assertEqual(res_cs["sections"], ["verse", "outro"])
        self.assertIn("V: Ins\nC16|\n% outro\nV: Ins\nG,16|", res_cs["abc"])

    def test_p1_5f_per_bar_accidental_scoping_on_merged_bars(self) -> None:
        # 1. K:C — Ins ^F8 followed by Vocal natural F8 => must emit =F8
        acc_c_abc = (
            "X:1\nM:4/4\nL:1/16\n"
            "V: Vocal\nV: Ins\nK:C\n"
            "V: Vocal\n"
            '"C"z8 F8|\n'
            "V: Ins\n"
            "^F8 z8|\n"
        )
        res1 = transfer_vocal_to_ins(acc_c_abc)
        self.assertIn("^F8=F8|", res1["abc"])

        # 2. K:C — Vocal ^F8 followed by Ins natural F8 => must emit =F8
        acc_rev_abc = (
            "X:1\nM:4/4\nL:1/16\n"
            "V: Vocal\nV: Ins\nK:C\n"
            "V: Vocal\n"
            '"C"^F8 z8|\n'
            "V: Ins\n"
            "z8 F8|\n"
        )
        res2 = transfer_vocal_to_ins(acc_rev_abc)
        self.assertIn("^F8=F8|", res2["abc"])

        # 3. K:G (F# in key sig) — Vocal =F8 followed by Ins key-sig F8 => must emit ^F8
        acc_g_abc = (
            "X:1\nM:4/4\nL:1/16\n"
            "V: Vocal\nV: Ins\nK:G\n"
            "V: Vocal\n"
            '"G"=F8 z8|\n'
            "V: Ins\n"
            "z8 F8|\n"
        )
        res3 = transfer_vocal_to_ins(acc_g_abc)
        self.assertIn("=F8^F8|", res3["abc"])

        # 4. Different octaves (^F vs f) do NOT interfere
        acc_oct_abc = (
            "X:1\nM:4/4\nL:1/16\n"
            "V: Vocal\nV: Ins\nK:C\n"
            "V: Vocal\n"
            '"C"z8 f8|\n'
            "V: Ins\n"
            "^F8 z8|\n"
        )
        res4 = transfer_vocal_to_ins(acc_oct_abc)
        self.assertIn("^F8f8|", res4["abc"])

        # 5. Dropped Ins accidental carrier restores ^ on surviving later Ins note
        acc_dropped_abc = (
            "X:1\nM:4/4\nL:1/16\n"
            "V: Vocal\nV: Ins\nK:C\n"
            "V: Vocal\n"
            '"C"C8 z8|\n'
            "V: Ins\n"
            "^F4 G4 F4 z4|\n"
        )
        res5 = transfer_vocal_to_ins(acc_dropped_abc)
        self.assertIn("C8^F4z4|", res5["abc"])

        # 6. Bracket chord accidental clash: Vocal ^E8 + Ins [CEG]8 => ^E8[C=EG]8
        acc_chord_abc = (
            "X:1\nM:4/4\nL:1/16\n"
            "V: Vocal\nV: Ins\nK:C\n"
            "V: Vocal\n"
            '"C"^E8 z8|\n'
            "V: Ins\n"
            "z8 [CEG]8|\n"
        )
        res6 = transfer_vocal_to_ins(acc_chord_abc)
        self.assertIn("^E8[C=EG]8|", res6["abc"])

    def test_p2_default_unit_length_and_no_dead_regexes(self) -> None:
        from tape_deck import score_transfer as st

        self.assertFalse(hasattr(st, "_BARLINE_RE"))
        self.assertFalse(hasattr(st, "_DURATION_RE"))

        # M:4/4 (>= 3/4) with omitted L: defaults to L:1/8 => 8 ticks/bar
        abc_44 = (
            "X:1\nM:4/4\n"
            "V: Vocal\nV: Ins\nK:C\n"
            'V: Vocal\n"C"C4 D4|\n'
            "V: Ins\nZ|\n"
        )
        res_44 = transfer_vocal_to_ins(abc_44)
        self.assertIn('"C"z8|', res_44["abc"])
        self.assertIn("C4D4|", res_44["abc"])

        # M:2/4 (< 3/4) with omitted L: defaults to L:1/16 => 8 ticks/bar
        abc_24 = (
            "X:1\nM:2/4\n"
            "V: Vocal\nV: Ins\nK:C\n"
            'V: Vocal\n"C"z4 C4|\n'
            "V: Ins\nZ|\n"
        )
        res_24 = transfer_vocal_to_ins(abc_24)
        self.assertIn('"C"z8|', res_24["abc"])
        self.assertIn("z4C4|", res_24["abc"])

        # M:6/8 (== 3/4 >= 3/4) with omitted L: defaults to L:1/8 => 6 ticks/bar
        abc_68 = (
            "X:1\nM:6/8\n"
            "V: Vocal\nV: Ins\nK:C\n"
            'V: Vocal\n"C"C3 D3|\n'
            "V: Ins\nZ|\n"
        )
        res_68 = transfer_vocal_to_ins(abc_68)
        self.assertIn('"C"z6|', res_68["abc"])
        self.assertIn("C3D3|", res_68["abc"])


class ScoreTransferRpcAndCliTests(unittest.TestCase):
    def test_worker_rpc_score_to_instrumental(self) -> None:
        with tempfile.TemporaryDirectory(prefix="td-score-rpc-") as tmp:
            worker = StudioWorker(home_dir=Path(tmp) / "home", fixture_mode=True)
            try:
                res = worker.handle(
                    "score.toInstrumental",
                    {"abc": YUE2_VECTOR_ABC, "overlap": "vocal"},
                )
                self.assertEqual(res["moved"], 2)
                self.assertEqual(res["trimmed"], 1)
                self.assertEqual(res["dropped"], 0)
                self.assertFalse(has_vocal_melody(res["abc"]))

                # Overlap error surfaces cleanly as AceMusicError
                with self.assertRaises(AceMusicError):
                    worker.handle(
                        "score.toInstrumental",
                        {"abc": YUE2_VECTOR_ABC, "overlap": "error"},
                    )
                with self.assertRaises(AceMusicError):
                    worker.handle("score.toInstrumental", {"abc": ""})
            finally:
                worker.shutdown()

    def test_cli_score_to_instrumental(self) -> None:
        env = os.environ.copy()
        env["PYTHONPATH"] = str(ROOT / "src")
        env["PYTHONUTF8"] = "1"
        with tempfile.TemporaryDirectory(prefix="td-score-cli-") as tmp:
            tmp_path = Path(tmp)
            env["TAPE_DECK_HOME"] = str(tmp_path / "home")
            in_abc = tmp_path / "vocal.abc"
            out_abc = tmp_path / "inst.abc"
            in_abc.write_text(YUE2_VECTOR_ABC, encoding="utf-8")

            # 1. --json + -o output.abc
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "tape_deck.cli",
                    "score",
                    "to-instrumental",
                    str(in_abc),
                    "-o",
                    str(out_abc),
                    "--json",
                ],
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["moved"], 2)
            self.assertEqual(payload["trimmed"], 1)
            self.assertEqual(payload["dropped"], 0)
            self.assertTrue(out_abc.is_file())
            self.assertEqual(out_abc.read_text(encoding="utf-8"), payload["abc"])
            self.assertFalse(has_vocal_melody(out_abc.read_text(encoding="utf-8")))

            # 2. --overlap error exits cleanly with code 1 and "Error:" message
            proc_err = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "tape_deck.cli",
                    "score",
                    "to-instrumental",
                    str(in_abc),
                    "--overlap",
                    "error",
                ],
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc_err.returncode, 1)
            self.assertIn("Error:", proc_err.stderr)

            # 3. Missing input file exits cleanly with code 1 and "Error:" message
            proc_missing = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "tape_deck.cli",
                    "score",
                    "to-instrumental",
                    str(tmp_path / "missing.abc"),
                ],
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc_missing.returncode, 1)
            self.assertIn("Error:", proc_missing.stderr)


if __name__ == "__main__":
    unittest.main()
