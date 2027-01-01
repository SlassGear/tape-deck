from __future__ import annotations

import array
import math
import random
import tempfile
import unittest
import wave
from pathlib import Path

from tape_deck.style_reverse import (
    _compute_mir_features,
    analyze_reference_audio,
    build_reverse_variation_recipe,
)

_NOTE_SEMITONE = {
    "C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4,
    "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9,
    "A#": 10, "Bb": 10, "B": 11,
}


def _midi_hz(midi: int) -> float:
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))


def _chord_midis(symbol: str, *, inversion: int = 0) -> tuple[int, list[int]]:
    s = symbol.strip()
    is_minor = s.endswith("m")
    root_name = s[:-1] if is_minor else s
    pc = _NOTE_SEMITONE[root_name]
    bass = 48 + pc  # C3..B3 (130-247 Hz)
    third = 60 + pc + (3 if is_minor else 4)
    fifth = 60 + pc + 7
    root_mid = 60 + pc
    voicing = [root_mid, third, fifth]
    if inversion == 1:
        voicing = [third, fifth, root_mid + 12]
        bass = 48 + ((pc + (3 if is_minor else 4)) % 12)
    return bass, voicing


def _synth_chord_stereo(
    chords: list[str],
    *,
    bpm: float = 120.0,
    beats_per_chord: int = 4,
    repeats: int = 3,
    sr: int = 22050,
    waveform: str = "rich",
    arpeggio: bool = False,
    drums: bool = False,
    inversion: int = 0,
) -> tuple[int, array.array, float]:
    beat_sec = 60.0 / bpm
    chord_sec = beat_sec * beats_per_chord
    seq = chords * repeats
    total_sec = len(seq) * chord_sec
    n_frames = int(round(total_sec * sr))
    buf = array.array("f", [0.0]) * (n_frames * 2)
    rng = random.Random(42)

    for c_idx, sym in enumerate(seq):
        bass_m, midis = _chord_midis(sym, inversion=inversion)
        bass_f = _midi_hz(bass_m)
        freqs = [_midi_hz(m) for m in midis]
        start_f = int(round(c_idx * chord_sec * sr))
        end_f = min(n_frames, int(round((c_idx + 1) * chord_sec * sr)))
        seg_len = max(1, end_f - start_f)

        for i in range(start_f, end_f):
            t = i / float(sr)
            local = (i - start_f) / float(seg_len)
            env = min(1.0, local * 25.0) * min(1.0, (1.0 - local) * 25.0)

            val = 0.0
            if arpeggio:
                # 16th-note 8-bit square-wave arpeggio + triangle bass
                step_idx = int((t / (beat_sec * 0.25))) % len(freqs)
                af = freqs[step_idx]
                sq = 1.0 if math.sin(2.0 * math.pi * af * t) >= 0.0 else -1.0
                bass_tri = (2.0 / math.pi) * math.asin(math.sin(2.0 * math.pi * bass_f * t))
                val = 0.24 * sq + 0.30 * bass_tri
            else:
                # Bass + rich triad harmonics
                val += 0.30 * math.sin(2.0 * math.pi * bass_f * t)
                val += 0.12 * math.sin(2.0 * math.pi * 2.0 * bass_f * t)
                for f in freqs:
                    if waveform == "square":
                        val += 0.14 * (1.0 if math.sin(2.0 * math.pi * f * t) >= 0.0 else -1.0)
                    else:
                        val += 0.18 * math.sin(2.0 * math.pi * f * t)
                        val += 0.07 * math.sin(2.0 * math.pi * 2.0 * f * t)
                        val += 0.03 * math.sin(2.0 * math.pi * 3.0 * f * t)

            val *= env
            if drums:
                beat_pos = (t % beat_sec) / beat_sec
                beat_num = int(t // beat_sec) % 4
                # Kick on beats 0 & 2
                if beat_num in (0, 2) and beat_pos < 0.12:
                    kick_f = 130.0 * math.exp(-beat_pos * 28.0) + 45.0
                    val += 0.35 * math.exp(-beat_pos * 25.0) * math.sin(2.0 * math.pi * kick_f * (beat_pos * beat_sec))
                # Snare noise burst on beats 1 & 3
                if beat_num in (1, 3) and beat_pos < 0.08:
                    val += 0.22 * math.exp(-beat_pos * 35.0) * rng.uniform(-1.0, 1.0)

            s = max(-0.98, min(0.98, val))
            buf[i * 2] = s
            buf[i * 2 + 1] = s

    return sr, buf, total_sec


def _write_wav(path: Path, sr: int, stereo: array.array) -> None:
    pcm = array.array("h", [int(max(-32767, min(32767, round(x * 32767.0)))) for x in stereo])
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def _canonical_cycle(seq: list[str]) -> tuple[str, ...]:
    if not seq:
        return ()
    return min(tuple(seq[i:] + seq[:i]) for i in range(len(seq)))


class ChordProgressionTests(unittest.TestCase):
    def test_pop_four_chord_c_major(self) -> None:
        sr, buf, dur = _synth_chord_stereo(["C", "G", "Am", "F"], bpm=120, repeats=3)
        mir = _compute_mir_features(sr, buf, dur)
        cp = mir["chord_progression"]
        self.assertTrue(cp["available"])
        self.assertEqual(_canonical_cycle(cp["chords"]), _canonical_cycle(["C", "G", "Am", "F"]))
        self.assertEqual(cp["pattern_id"], "pop-four-chord")
        self.assertGreaterEqual(cp["confidence"], 0.70)
        self.assertEqual(cp["confidence_level"], "high")

    def test_minor_epic_d_minor(self) -> None:
        sr, buf, dur = _synth_chord_stereo(["Dm", "Bb", "C", "A"], bpm=132, repeats=3)
        mir = _compute_mir_features(sr, buf, dur)
        cp = mir["chord_progression"]
        self.assertTrue(cp["available"])
        self.assertEqual(_canonical_cycle(cp["chords"]), _canonical_cycle(["Dm", "Bb", "C", "A"]))
        self.assertEqual(cp["pattern_id"], "minor-epic")
        self.assertGreaterEqual(cp["confidence"], 0.70)

    def test_royal_road_g_major(self) -> None:
        sr, buf, dur = _synth_chord_stereo(["C", "D", "Bm", "Em"], bpm=114, repeats=3)
        mir = _compute_mir_features(sr, buf, dur)
        cp = mir["chord_progression"]
        self.assertTrue(cp["available"])
        self.assertEqual(_canonical_cycle(cp["chords"]), _canonical_cycle(["C", "D", "Bm", "Em"]))
        self.assertGreaterEqual(cp["confidence"], 0.70)

    def test_andalusian_e_minor(self) -> None:
        sr, buf, dur = _synth_chord_stereo(["Em", "D", "C", "B"], bpm=126, repeats=3)
        mir = _compute_mir_features(sr, buf, dur)
        cp = mir["chord_progression"]
        self.assertTrue(cp["available"])
        self.assertEqual(_canonical_cycle(cp["chords"]), _canonical_cycle(["Em", "D", "C", "B"]))
        self.assertGreaterEqual(cp["confidence"], 0.65)

    def test_jazz_ii_v_i_f_major(self) -> None:
        sr, buf, dur = _synth_chord_stereo(["Gm", "C", "F"], bpm=92, beats_per_chord=4, repeats=4)
        mir = _compute_mir_features(sr, buf, dur)
        cp = mir["chord_progression"]
        self.assertTrue(cp["available"])
        self.assertEqual(_canonical_cycle(cp["chords"]), _canonical_cycle(["Gm", "C", "F"]))
        self.assertGreaterEqual(cp["confidence"], 0.65)

    def test_8bit_arpeggio_progression(self) -> None:
        sr, buf, dur = _synth_chord_stereo(["Dm", "Bb", "C", "A"], bpm=144, repeats=3, arpeggio=True)
        mir = _compute_mir_features(sr, buf, dur)
        cp = mir["chord_progression"]
        self.assertTrue(cp["available"])
        self.assertEqual(_canonical_cycle(cp["chords"]), _canonical_cycle(["Dm", "Bb", "C", "A"]))
        self.assertGreaterEqual(cp["confidence"], 0.55)

    def test_drummed_backing_progression(self) -> None:
        sr, buf, dur = _synth_chord_stereo(["C", "G", "Am", "F"], bpm=120, repeats=3, drums=True)
        mir = _compute_mir_features(sr, buf, dur)
        cp = mir["chord_progression"]
        self.assertTrue(cp["available"])
        self.assertEqual(_canonical_cycle(cp["chords"]), _canonical_cycle(["C", "G", "Am", "F"]))
        self.assertGreaterEqual(cp["confidence"], 0.60)

    def test_first_inversion_triads(self) -> None:
        sr, buf, dur = _synth_chord_stereo(["C", "G", "Am", "F"], bpm=116, repeats=3, inversion=1)
        mir = _compute_mir_features(sr, buf, dur)
        cp = mir["chord_progression"]
        self.assertTrue(cp["available"])
        self.assertEqual(_canonical_cycle(cp["chords"]), _canonical_cycle(["C", "G", "Am", "F"]))
        self.assertGreaterEqual(cp["confidence"], 0.60)

    def test_negative_white_noise_unavailable(self) -> None:
        sr = 22050
        dur = 12.0
        n_frames = int(sr * dur)
        rng = random.Random(7)
        buf = array.array("f", [0.0]) * (n_frames * 2)
        for i in range(n_frames):
            v = rng.uniform(-0.35, 0.35)
            buf[i * 2] = v
            buf[i * 2 + 1] = v
        mir = _compute_mir_features(sr, buf, dur)
        cp = mir["chord_progression"]
        self.assertFalse(cp["available"])
        self.assertLess(cp["confidence"], 0.30)

    def test_negative_pure_percussion_low_or_unavailable(self) -> None:
        sr = 22050
        dur = 12.0
        n_frames = int(sr * dur)
        beat_sec = 0.5
        rng = random.Random(99)
        buf = array.array("f", [0.0]) * (n_frames * 2)
        for i in range(n_frames):
            t = i / float(sr)
            bp = (t % beat_sec) / beat_sec
            v = 0.0
            if bp < 0.09:
                v = 0.5 * math.exp(-bp * 35.0) * rng.uniform(-1.0, 1.0)
            buf[i * 2] = v
            buf[i * 2 + 1] = v
        mir = _compute_mir_features(sr, buf, dur)
        cp = mir["chord_progression"]
        self.assertTrue((not cp["available"]) or cp["confidence"] < 0.40)

    def test_negative_monophonic_sine_low_confidence(self) -> None:
        sr = 22050
        notes = [60, 62, 64, 65, 67, 65, 64, 62] * 3
        note_sec = 0.5
        dur = len(notes) * note_sec
        n_frames = int(sr * dur)
        buf = array.array("f", [0.0]) * (n_frames * 2)
        for idx, m in enumerate(notes):
            f = _midi_hz(m)
            s0 = int(idx * note_sec * sr)
            s1 = min(n_frames, int((idx + 1) * note_sec * sr))
            for i in range(s0, s1):
                v = 0.4 * math.sin(2.0 * math.pi * f * (i / float(sr)))
                buf[i * 2] = v
                buf[i * 2 + 1] = v
        mir = _compute_mir_features(sr, buf, dur)
        cp = mir["chord_progression"]
        self.assertLess(cp["confidence"], 0.45)
        self.assertEqual(cp["confidence_level"], "low")

    def test_negative_short_sfx_unavailable(self) -> None:
        sr, buf, dur = _synth_chord_stereo(["C", "G"], bpm=120, beats_per_chord=2, repeats=1)
        self.assertLess(dur, 4.0)
        mir = _compute_mir_features(sr, buf, dur)
        cp = mir["chord_progression"]
        self.assertFalse(cp["available"])
        self.assertEqual(cp["confidence"], 0.0)

    def test_reference_only_never_mutates_reverse_or_variation_prompts(self) -> None:
        sr, buf, dur = _synth_chord_stereo(["Dm", "Bb", "C", "A"], bpm=132, repeats=3)
        with tempfile.TemporaryDirectory(prefix="tape-deck-chords-") as td:
            wav_path = Path(td) / "minor_epic.wav"
            _write_wav(wav_path, sr, buf)
            analysis = analyze_reference_audio(
                wav_path,
                require_onnx=False,
                allow_fallback=True,
                auto_install_onnx=False,
            )
        cp = analysis["chord_progression"]
        self.assertTrue(cp["available"])
        self.assertEqual(cp["pattern_id"], "minor-epic")
        self.assertGreaterEqual(cp["confidence_pct"], 70)
        self.assertNotIn("harmonic chord progression", analysis["prompt_en"].lower())
        self.assertNotIn("和弦进行", analysis["prompt_zh"])

        faithful_var = build_reverse_variation_recipe(analysis, variation_mode="faithful")
        self.assertEqual(faithful_var["prompt_en"], analysis["prompt_en"])
        self.assertEqual(faithful_var["prompt_zh"], analysis["prompt_zh"])

        twist_var = build_reverse_variation_recipe(analysis, variation_mode="fresh-twist")
        self.assertNotIn("harmonic chord progression", twist_var["prompt_en"].lower())
        self.assertNotIn("和弦进行", twist_var["prompt_zh"])


if __name__ == "__main__":
    unittest.main()
