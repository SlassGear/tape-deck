"""V8.4 regression tests for Mandatory CPU ONNX contract, 12-TET Parabolic Chromagram,
19-Scale Modal Fitter, Spectral Profile, Closed-Loop Track QA, Static Prompt-Trap Linter,
and updated Preset #70 invariants.
"""

from __future__ import annotations

import argparse
import array
import io
import json
import math
import os
import tempfile
import unittest
import wave
from pathlib import Path
from typing import Any
from unittest import mock

from tape_deck.audio_tagger import (
    PANNS_SECONDARY_VOCAL_SOLO_THRESHOLD,
    PANNS_VOCAL_THRESHOLD,
    OnnxTaggerRequiredError,
    _evaluate_vocal_gate,
    ensure_local_audio_tagger,
    tag_audio_instruments,
)
from tape_deck.cli import _cmd_reverse
from tape_deck.client import AceMusicManager, ProjectPaths
from tape_deck.musician import PRESET_BY_ID, compile_musician_recipe
from tape_deck.qa import (
    analyze_abc_melody_health,
    evaluate_track,
    evaluate_track_record_qa,
)
from tape_deck.qa_gate import lint_prompt_and_recipe
from tape_deck.style_reverse import (
    _build_spectral_profile,
    _compute_mir_features,
    analyze_modal_scale_profile,
)
from tape_deck.worker import StudioWorker


def _write_stereo_wav(path: Path, sr: int, left: list[float], right: list[float]) -> Path:
    n = min(len(left), len(right))
    pcm = array.array("h", [0] * (n * 2))
    for i in range(n):
        lv = max(-1.0, min(1.0, left[i]))
        rv = max(-1.0, min(1.0, right[i]))
        pcm[i * 2] = int(round(lv * 28000.0))
        pcm[i * 2 + 1] = int(round(rv * 28000.0))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return path


def _make_balanced_music_wav(
    dest: Path,
    *,
    duration: float = 16.0,
    sr: int = 44100,
    bpm: float = 156.0,
    sub_heavy: bool = False,
) -> Path:
    """Synthesize a clean 44.1 kHz stereo WAV for QA & style-reverse tests (pure stdlib)."""
    n = int(round(sr * duration))
    beat_period = 60.0 / bpm
    two_pi = 2.0 * math.pi
    left = [0.0] * n
    right = [0.0] * n

    # D minor / D Dorian pitch frequencies: D3, F3, A3, D4, E4, F4, A4, B4, C5
    melody_freqs = (587.33, 659.25, 698.46, 880.0, 987.77, 1046.5, 880.0, 698.46)
    for i in range(n):
        t = i / sr
        beat_idx = int(t / beat_period)
        phase = t % beat_period
        env = min(1.0, phase / 0.008) * (0.35 + 0.65 * math.exp(-phase * 5.0))
        f_mel = melody_freqs[beat_idx % len(melody_freqs)]

        if sub_heavy:
            # Dominated by <250 Hz low band (~78% power) with recessed mid-band (~20%, >=12% & <24%)
            l_val = (
                0.56 * math.sin(two_pi * 73.42 * t)      # D2 sub bass
                + 0.42 * math.sin(two_pi * 110.0 * t)    # A2 bass
                + 0.32 * math.sin(two_pi * 146.83 * t)   # D3 low
                + 0.30 * math.sin(two_pi * f_mel * t)    # recessed lead
                + 0.24 * math.sin(two_pi * 349.23 * t)   # F4 mid
                + 0.08 * math.sin(two_pi * 3520.0 * t)
            )
            r_val = (
                0.56 * math.sin(two_pi * 73.42 * t + 0.15)
                + 0.42 * math.sin(two_pi * 110.0 * t + 0.25)
                + 0.32 * math.sin(two_pi * 146.83 * t + 0.3)
                + 0.30 * math.sin(two_pi * f_mel * t + 0.6)
                + 0.24 * math.sin(two_pi * 349.23 * t + 0.45)
                + 0.08 * math.sin(two_pi * 3520.0 * t + 0.9)
            )
        else:
            # Lead-forward balanced mix with D minor/Dorian harmonic energy
            l_val = (
                0.24 * math.sin(two_pi * 146.83 * t)     # D3
                + 0.32 * math.sin(two_pi * 293.66 * t)   # D4
                + 0.26 * math.sin(two_pi * 349.23 * t)   # F4
                + 0.24 * math.sin(two_pi * 440.0 * t)    # A4
                + 0.28 * math.sin(two_pi * f_mel * t)    # active melody
                + 0.10 * math.sin(two_pi * 3520.0 * t)
            )
            r_val = (
                0.24 * math.sin(two_pi * 146.83 * t + 0.2)
                + 0.32 * math.sin(two_pi * 293.66 * t + 0.45)
                + 0.26 * math.sin(two_pi * 349.23 * t + 0.7)
                + 0.24 * math.sin(two_pi * 440.0 * t + 0.3)
                + 0.28 * math.sin(two_pi * f_mel * t + 0.85)
                + 0.10 * math.sin(two_pi * 3520.0 * t + 1.1)
            )
        left[i] = 0.55 * env * l_val
        right[i] = 0.55 * env * r_val
    return _write_stereo_wav(dest, sr, left, right)


def _make_chroma(weights: dict[int, float]) -> list[float]:
    vec = [0.0] * 12
    for pc, w in weights.items():
        vec[pc % 12] = float(w)
    total = sum(vec)
    if total <= 0:
        return [1.0 / 12.0] * 12
    return [v / total for v in vec]


# Exact old #70 collapsed ABC pattern: 2-bar monotone chugs on E, B, A
_OLD_PRESET70_COLLAPSED_ABC = """X:1
T:
M:4/4
L:1/16
Q:1/4=150
V: Ins clef=treble name="Ins Melody" snm="Inst."
K:Em
V: Ins
E,2E,2E,2E,2 E,2E,2E,2E,2|E,2E,2E,2E,2 E,2E,2E,2E,2|
B,2B,2B,2B,2 B,2B,2B,2B,2|B,2B,2B,2B,2 B,2B,2B,2B,2|
A,2A,2A,2A,2 A,2A,2A,2A,2|A,2A,2A,2A,2 A,2A,2A,2A,2|
"""

_RICH_MELODY_ABC = """X:1
T:
M:4/4
L:1/16
Q:1/4=156
V: Ins clef=treble name="Ins Melody" snm="Inst."
K:Dm
V: Ins
d2f2a2d'2 c'2b2a2g2|f2e2d2f2 a2^c'2d'4|
a2g2f2e2 d2f2a2b2|c'2b2a2g2 f2e2d4|
"""

_CLEAN_OCTAVE_TRIAD_ARP_ABC = """X:1
T:
M:4/4
L:1/16
Q:1/4=140
V: Ins clef=treble name="Ins Melody" snm="Inst."
K:Dm
V: Ins
D2F2A2d2 f2a2f2d2|A2F2D2F2 A2d2f2a2|
d2A2F2D2 F2A2d2f2|a2f2d2A2 F2A2d4|
"""


# ---------------------------------------------------------------------------
# 1. Mandatory CPU ONNX Contract (audio_tagger.py, client.py, worker.py, cli.py)
# ---------------------------------------------------------------------------
class TestMandatoryOnnxContract(unittest.TestCase):
    def test_tag_audio_instruments_require_onnx_runtime_missing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="v84-onnx-rt-") as tmp:
            wav = _make_balanced_music_wav(Path(tmp) / "clip.wav", duration=2.0, sr=22050)
            fake_status = {
                "onnx_ready": False,
                "runtime_ready": False,
                "model_path": str(Path(tmp) / "panns_mnv2.onnx"),
                "provider": "builtin-acoustic",
                "model_size_mb": 20,
            }
            with mock.patch("tape_deck.audio_tagger.get_tagger_status", return_value=fake_status):
                with self.assertRaises(OnnxTaggerRequiredError) as ctx:
                    tag_audio_instruments(wav, require_onnx=True, auto_install=False)
            self.assertEqual(ctx.exception.reason, "runtime_missing")
            self.assertEqual(ctx.exception.model_path, fake_status["model_path"])

    def test_tag_audio_instruments_require_onnx_model_missing_no_auto_install(self) -> None:
        with tempfile.TemporaryDirectory(prefix="v84-onnx-model-") as tmp:
            wav = _make_balanced_music_wav(Path(tmp) / "clip.wav", duration=2.0, sr=22050)
            fake_status = {
                "onnx_ready": False,
                "runtime_ready": True,
                "model_path": str(Path(tmp) / "panns_mnv2.onnx"),
                "provider": "builtin-acoustic",
                "model_size_mb": 20,
            }
            with (
                mock.patch("tape_deck.audio_tagger.get_tagger_status", return_value=fake_status),
                mock.patch("tape_deck.audio_tagger.install_local_audio_tagger") as mock_install,
            ):
                with self.assertRaises(OnnxTaggerRequiredError) as ctx:
                    tag_audio_instruments(wav, require_onnx=True, auto_install=False)
            self.assertEqual(ctx.exception.reason, "model_missing")
            mock_install.assert_not_called()

    def test_tag_audio_instruments_require_onnx_inference_failed(self) -> None:
        with tempfile.TemporaryDirectory(prefix="v84-onnx-inf-") as tmp:
            wav = _make_balanced_music_wav(Path(tmp) / "clip.wav", duration=2.0, sr=22050)
            model_path = Path(tmp) / "panns_mnv2.onnx"
            model_path.write_bytes(b"0" * 16)
            fake_status = {
                "onnx_ready": True,
                "runtime_ready": True,
                "model_path": str(model_path),
                "provider": "onnx-panns",
                "model_size_mb": 20,
            }

            class _BoomSession:
                def get_inputs(self) -> list[Any]:
                    return [mock.Mock(name="inp", shape=[None, 160000])]

                def run(self, *_args: Any, **_kwargs: Any) -> Any:
                    raise RuntimeError("simulated ONNX Runtime graph failure")

            with (
                mock.patch("tape_deck.audio_tagger.get_tagger_status", return_value=fake_status),
                mock.patch("tape_deck.audio_tagger._decode_mono_32k_f32", return_value=[0.01] * 32000),
                mock.patch("tape_deck.audio_tagger._get_cached_onnx_session", return_value=_BoomSession()),
            ):
                # Inject fake numpy/onnxruntime modules if absent in test environment
                import sys
                import types

                class _FakeArr:
                    def __init__(self, data: list[float]) -> None:
                        self._data = list(data)
                        self.size = len(self._data)

                    def __getitem__(self, sl: Any) -> "_FakeArr":
                        return _FakeArr(self._data[sl])

                fake_np = types.SimpleNamespace(
                    float32=float,
                    asarray=lambda seq, dtype=None: _FakeArr(seq),
                    pad=lambda arr, pw, mode="constant": _FakeArr(arr._data + [0.0] * int(pw[1])),
                    stack=lambda items, axis=0: items,
                )
                fake_ort = types.SimpleNamespace(InferenceSession=mock.Mock())
                injected = {}
                if "numpy" not in sys.modules:
                    injected["numpy"] = fake_np
                if "onnxruntime" not in sys.modules:
                    injected["onnxruntime"] = fake_ort
                with mock.patch.dict(sys.modules, injected):
                    with self.assertRaises(OnnxTaggerRequiredError) as ctx:
                        tag_audio_instruments(wav, require_onnx=True, auto_install=False)
            self.assertEqual(ctx.exception.reason, "inference_failed")
            self.assertIn("simulated ONNX Runtime graph failure", str(ctx.exception))

    def test_tag_audio_instruments_require_onnx_false_falls_back_to_builtin_acoustic(self) -> None:
        with tempfile.TemporaryDirectory(prefix="v84-onnx-fb-") as tmp:
            wav = _make_balanced_music_wav(Path(tmp) / "clip.wav", duration=2.0, sr=22050)
            fake_status = {
                "onnx_ready": False,
                "runtime_ready": False,
                "model_path": str(Path(tmp) / "panns_mnv2.onnx"),
                "provider": "builtin-acoustic",
                "model_size_mb": 20,
            }
            mir_stub = {
                "duration_seconds": 30.0,
                "recommended_mode": "instrumental",
                "metrics": {
                    "low_band_ratio": 0.30,
                    "mid_band_ratio": 0.52,
                    "high_band_ratio": 0.12,
                    "spectral_centroid_hz": 1800.0,
                    "spectral_flatness": 0.18,
                    "onset_density_hz": 2.4,
                    "stereo_width": 0.26,
                    "crest_factor_db": 12.0,
                    "dynamic_swell_db": 0.5,
                },
                "descriptors": {"brightness": "balanced", "rhythm": "mid-groove", "dynamics": "expressive"},
            }
            with mock.patch("tape_deck.audio_tagger.get_tagger_status", return_value=fake_status):
                res = tag_audio_instruments(wav, mir=mir_stub, require_onnx=False, auto_install=False)
            self.assertEqual(res["engine"], "builtin-acoustic")
            self.assertEqual(res["windows_analyzed"], 0)
            self.assertFalse(res["vocals"]["has_vocals"])
            self.assertIsInstance(res["tags"], list)
            self.assertGreater(len(res["tags"]), 0)

    def test_evaluate_vocal_gate_primary_vs_secondary_solo(self) -> None:
        # Primary threshold boundary (0.16)
        self.assertEqual(PANNS_VOCAL_THRESHOLD, 0.16)
        self.assertEqual(PANNS_SECONDARY_VOCAL_SOLO_THRESHOLD, 0.35)

        has_v, prob, lbl = _evaluate_vocal_gate({"singing": 0.159})
        self.assertFalse(has_v)
        self.assertIsNone(lbl)
        self.assertAlmostEqual(prob, 0.159, places=3)

        has_v, prob, lbl = _evaluate_vocal_gate({"singing": 0.16})
        self.assertTrue(has_v)
        self.assertEqual(lbl, "singing")
        self.assertAlmostEqual(prob, 0.16, places=3)

        # Secondary delivery classes (screaming/whispering/humming) must NOT false-trigger below 0.35
        has_v, _prob, lbl = _evaluate_vocal_gate({"screaming": 0.34, "whispering": 0.29, "humming": 0.31})
        self.assertFalse(has_v)
        self.assertIsNone(lbl)

        # Secondary solo fires at >= 0.35
        has_v, prob, lbl = _evaluate_vocal_gate({"screaming": 0.35})
        self.assertTrue(has_v)
        self.assertEqual(lbl, "screaming")
        self.assertAlmostEqual(prob, 0.35, places=3)

        # Primary wins over secondary when both clear thresholds
        has_v, prob, lbl = _evaluate_vocal_gate({"female-singing": 0.22, "humming": 0.40})
        self.assertTrue(has_v)
        self.assertEqual(lbl, "female-singing")
        self.assertAlmostEqual(prob, 0.22, places=3)

        # Empty / malformed inputs stay safe
        has_v, prob, lbl = _evaluate_vocal_gate({"singing": float("nan"), "unknown-label": 0.99})
        self.assertFalse(has_v)
        self.assertEqual(prob, 0.0)
        self.assertIsNone(lbl)

    def test_ensure_local_audio_tagger_auto_install_false_never_downloads(self) -> None:
        with tempfile.TemporaryDirectory(prefix="v84-ensure-no-dl-") as tmp:
            models_dir = Path(tmp) / "models"
            models_dir.mkdir(parents=True)
            with mock.patch("tape_deck.audio_tagger.install_local_audio_tagger") as mock_install:
                status = ensure_local_audio_tagger(models_dir, auto_install=False)
            mock_install.assert_not_called()
            self.assertFalse(status["onnx_ready"])
            self.assertIn("runtime_ready", status)
            self.assertIn("model_path", status)
            self.assertEqual(status["provider"], "builtin-acoustic")

    def test_manager_doctor_includes_audio_tagger_status(self) -> None:
        with tempfile.TemporaryDirectory(prefix="v84-doctor-") as tmp:
            home = Path(tmp) / "home"
            mgr = AceMusicManager(ProjectPaths.discover(home))
            with (
                mock.patch.object(mgr, "detect_binary", return_value=None),
                mock.patch.object(mgr, "detect_runtime_python", return_value=None),
                mock.patch.object(mgr, "service_status", return_value={"running": False, "host": "127.0.0.1:8001"}),
            ):
                doc = mgr.doctor()
            self.assertIn("audio_tagger", doc)
            tagger = doc["audio_tagger"]
            self.assertIsInstance(tagger, dict)
            for key in ("onnx_ready", "runtime_ready", "model_path", "provider", "model_size_mb"):
                self.assertIn(key, tagger)
            self.assertFalse(tagger["onnx_ready"])
            self.assertEqual(tagger["provider"], "builtin-acoustic")

    def test_studio_worker_style_reverse_strict_onnx_vs_fixture_fallback(self) -> None:
        with tempfile.TemporaryDirectory(prefix="v84-worker-rev-") as tmp:
            tmp_path = Path(tmp)
            wav = _make_balanced_music_wav(tmp_path / "ref_14s.wav", duration=14.0, sr=22050)
            fake_missing = {
                "onnx_ready": False,
                "runtime_ready": False,
                "model_path": str(tmp_path / "missing_panns.onnx"),
                "provider": "builtin-acoustic",
                "model_size_mb": 20,
            }

            # Production worker (fixture_mode=False): strict ONNX raises [ONNX_TAGGER_REQUIRED]
            prod_worker = StudioWorker(home_dir=tmp_path / "home-prod", fixture_mode=False)
            try:
                with mock.patch("tape_deck.audio_tagger.get_tagger_status", return_value=fake_missing):
                    with self.assertRaises(RuntimeError) as ctx:
                        prod_worker.handle("style.reverse", {"audio_path": str(wav)})
                self.assertIn("[ONNX_TAGGER_REQUIRED]", str(ctx.exception))
            finally:
                prod_worker.shutdown()

            # Fixture worker (fixture_mode=True): falls back cleanly to builtin-acoustic
            fix_worker = StudioWorker(home_dir=tmp_path / "home-fix", fixture_mode=True)
            try:
                with mock.patch("tape_deck.audio_tagger.get_tagger_status", return_value=fake_missing):
                    res = fix_worker.handle("style.reverse", {"audio_path": str(wav)})
                self.assertIsInstance(res, dict)
                self.assertIn("prompt_en", res)
                self.assertIn("modal_profile", res)
                self.assertIn("spectral_profile", res)
            finally:
                fix_worker.shutdown()

    def test_cli_reverse_strict_onnx_vs_allow_fallback(self) -> None:
        with tempfile.TemporaryDirectory(prefix="v84-cli-rev-") as tmp:
            tmp_path = Path(tmp)
            wav = _make_balanced_music_wav(tmp_path / "ref_12s.wav", duration=12.0, sr=22050)
            mgr = AceMusicManager(ProjectPaths.discover(tmp_path / "home"))
            fake_missing = {
                "onnx_ready": False,
                "runtime_ready": False,
                "model_path": str(tmp_path / "missing_panns.onnx"),
                "provider": "builtin-acoustic",
                "model_size_mb": 20,
            }

            base_args = dict(
                detect=False,
                install_tagger=False,
                audio_file=str(wav),
                provider="local-tagger",
                cli=None,
                priority=None,
                variation="faithful",
                blueprint=None,
                mashup_ensemble=None,
                bridge_solo=None,
                generate=False,
                json=True,
                quiet=True,
            )

            # Default CLI (allow_fallback=False): fails cleanly with return code 1
            err_buf = io.StringIO()
            with (
                mock.patch("tape_deck.audio_tagger.get_tagger_status", return_value=fake_missing),
                mock.patch("sys.stderr", err_buf),
            ):
                rc_strict = _cmd_reverse(mgr, argparse.Namespace(**base_args, allow_fallback=False))
            self.assertEqual(rc_strict, 1)
            self.assertIn("onnx", err_buf.getvalue().lower())

            # With --allow-fallback: succeeds cleanly with JSON output
            out_buf = io.StringIO()
            with (
                mock.patch("tape_deck.audio_tagger.get_tagger_status", return_value=fake_missing),
                mock.patch("sys.stdout", out_buf),
            ):
                rc_fb = _cmd_reverse(mgr, argparse.Namespace(**base_args, allow_fallback=True))
            self.assertEqual(rc_fb, 0)
            payload = json.loads(out_buf.getvalue())
            self.assertIn("modal_profile", payload)
            self.assertIn("spectral_profile", payload)


# ---------------------------------------------------------------------------
# 2. 12-TET Parabolic Chromagram, 19-Scale Modal Fitter & Spectral Profile
# ---------------------------------------------------------------------------
class TestParabolicChromaModalFitterAndSpectralProfile(unittest.TestCase):
    def test_parabolic_chromagram_sharp_peak_resolution_on_d_dorian_wav(self) -> None:
        """Synthesize a pure D-Dorian + C# leading-tone chord stream and confirm parabolic chroma focus."""
        sr = 22050
        duration = 6.0
        n = int(sr * duration)
        two_pi = 2.0 * math.pi
        # D4(293.66), F4(349.23), A4(440.00), B4(493.88), C#5(554.37)
        tones = ((293.66, 0.30), (349.23, 0.24), (440.0, 0.26), (493.88, 0.22), (554.37, 0.14))
        stereo = array.array("f", [0.0] * (n * 2))
        for i in range(n):
            t = i / sr
            v = sum(amp * math.sin(two_pi * freq * t) for freq, amp in tones)
            stereo[i * 2] = v
            stereo[i * 2 + 1] = v

        mir = _compute_mir_features(sr, stereo, duration)
        chroma = mir["chroma"]
        self.assertEqual(len(chroma), 12)
        # Pitch classes: D=2, F=5, A=9, B=11, C#=1 should hold almost all parabolic peak energy
        target_energy = chroma[2] + chroma[5] + chroma[9] + chroma[11] + chroma[1]
        self.assertGreater(target_energy, 0.88)
        # Natural 6 (B=11) should dominate b6 (Bb=10), and raised #7 (C#=1) should be sharp
        self.assertGreater(chroma[11], chroma[10] * 4.0)
        self.assertGreater(chroma[1], 0.065)

    def test_analyze_modal_scale_profile_d_dorian_with_raised_leading_tone(self) -> None:
        # Root D = pc 2; Dorian = D(2), E(4), F(5), G(7), A(9), B(11), C(0); plus #7 C#(1) >= 6.5%
        chroma = _make_chroma({
            2: 18.0,   # 1 (D)
            4: 10.0,   # 2 (E)
            5: 16.0,   # b3 (F)
            7: 11.0,   # 4 (G)
            9: 15.0,   # 5 (A)
            11: 12.0,  # 6 (B) - characteristic Dorian natural 6th
            0: 10.0,   # b7 (C)
            1: 8.0,    # #7 (C#) - raised leading tone >= 6.5%
        })
        prof = analyze_modal_scale_profile(chroma, "D", "minor")
        self.assertEqual(prof["primary_mode"], "dorian")
        self.assertGreaterEqual(prof["intervals_pct"]["#7"], 6.5)
        trait_ids = [t["id"] for t in prof["hybrid_traits"]]
        self.assertIn("raised-leading-tone", trait_ids)

    def test_analyze_modal_scale_profile_e_phrygian(self) -> None:
        # Root E = pc 4; Phrygian = E(4), F(5, b2), G(7), A(9), B(11), C(0), D(2)
        chroma = _make_chroma({
            4: 20.0,   # 1 (E)
            5: 15.0,   # b2 (F) - strong Phrygian semitone
            7: 16.0,   # b3 (G)
            9: 12.0,   # 4 (A)
            11: 15.0,  # 5 (B)
            0: 12.0,   # b6 (C)
            2: 10.0,   # b7 (D)
        })
        prof = analyze_modal_scale_profile(chroma, "E", "minor")
        self.assertEqual(prof["primary_mode"], "phrygian")
        self.assertGreaterEqual(prof["intervals_pct"]["b2"], 14.0)

    def test_analyze_modal_scale_profile_c_harmonic_minor(self) -> None:
        # Root C = pc 0; Harmonic Minor = C(0), D(2), Eb(3), F(5), G(7), Ab(8, b6), B(11, #7)
        chroma = _make_chroma({
            0: 20.0,   # 1 (C)
            2: 11.0,   # 2 (D)
            3: 15.0,   # b3 (Eb)
            5: 11.0,   # 4 (F)
            7: 15.0,   # 5 (G)
            8: 14.0,   # b6 (Ab)
            11: 14.0,  # #7 (B)
        })
        prof = analyze_modal_scale_profile(chroma, "C", "minor")
        self.assertEqual(prof["primary_mode"], "harmonic-minor")
        self.assertGreaterEqual(prof["intervals_pct"]["#7"], 13.0)
        self.assertGreaterEqual(prof["intervals_pct"]["b6"], 13.0)

    def test_analyze_modal_scale_profile_e_japanese_hirajoshi(self) -> None:
        # Root E = pc 4; Hirajoshi (0, 2, 3, 7, 8) = E(4), F#(6), G(7), B(11), C(0)
        chroma = _make_chroma({
            4: 24.0,   # 1 (E)
            6: 18.0,   # 2 (F#)
            7: 20.0,   # b3 (G)
            11: 20.0,  # 5 (B)
            0: 18.0,   # b6 (C)
        })
        # Pure 5-note hemitonic Japanese scale should trigger even without ethnic genre hints
        prof = analyze_modal_scale_profile(chroma, "E", "minor", detected_genres=[])
        self.assertEqual(prof["primary_mode"], "japanese-hirajoshi")
        self.assertGreaterEqual(prof["in_scale_pct"], 95.0)

    def test_analyze_modal_scale_profile_ethnic_pentatonic_gating_gong_and_yu(self) -> None:
        # C Major Pentatonic (1-2-3-5-6): C(0), D(2), E(4), G(7), A(9)
        gong_chroma = _make_chroma({0: 24.0, 2: 18.0, 4: 20.0, 7: 20.0, 9: 18.0})
        # Western pop genre: must NOT false-trigger chinese-gong
        pop_prof = analyze_modal_scale_profile(
            gong_chroma,
            "C",
            "major",
            detected_genres=[{"key": "pop", "confidence": 0.65}],
        )
        self.assertNotEqual(pop_prof["primary_mode"], "chinese-gong")
        self.assertEqual(pop_prof["primary_mode"], "ionian")

        # Asian/traditional genre confirmation: MUST trigger chinese-gong
        asian_gong = analyze_modal_scale_profile(
            gong_chroma,
            "C",
            "major",
            detected_genres=[{"key": "asian", "confidence": 0.25}, {"key": "traditional", "confidence": 0.18}],
        )
        self.assertEqual(asian_gong["primary_mode"], "chinese-gong")

        # A Minor Pentatonic (1-b3-4-5-b7): A(9), C(0), D(2), E(4), G(7)
        yu_chroma = _make_chroma({9: 24.0, 0: 19.0, 2: 18.0, 4: 21.0, 7: 18.0})
        pop_minor = analyze_modal_scale_profile(
            yu_chroma,
            "A",
            "minor",
            detected_genres=[{"key": "pop", "confidence": 0.55}, {"key": "rock", "confidence": 0.30}],
        )
        self.assertNotEqual(pop_minor["primary_mode"], "chinese-yu")
        self.assertEqual(pop_minor["primary_mode"], "aeolian")

        asian_yu = analyze_modal_scale_profile(
            yu_chroma,
            "A",
            "minor",
            detected_genres=[{"key": "traditional", "confidence": 0.22}],
        )
        self.assertEqual(asian_yu["primary_mode"], "chinese-yu")

    def test_build_spectral_profile_classifications(self) -> None:
        # 1. sub-heavy + mono_hardware + blistering
        sub_prof = _build_spectral_profile({
            "metrics": {
                "low_band_ratio": 0.74,
                "mid_band_ratio": 0.21,
                "high_band_ratio": 0.05,
                "stereo_width": 0.012,
                "onset_density_hz": 6.4,
            }
        })
        self.assertEqual(sub_prof["balance_label"], "sub-heavy")
        self.assertTrue(sub_prof["mono_hardware"])
        self.assertEqual(sub_prof["note_density_label"], "blistering")
        self.assertEqual(sub_prof["low_pct"], 74.0)
        self.assertEqual(sub_prof["mid_pct"], 21.0)

        # 2. lead-forward + stereo + driving
        lead_prof = _build_spectral_profile({
            "metrics": {
                "low_band_ratio": 0.42,
                "mid_band_ratio": 0.48,
                "high_band_ratio": 0.10,
                "stereo_width": 0.18,
                "onset_density_hz": 4.1,
            }
        })
        self.assertEqual(lead_prof["balance_label"], "lead-forward")
        self.assertFalse(lead_prof["mono_hardware"])
        self.assertEqual(lead_prof["note_density_label"], "driving")

        # 3. bright-thin + sparse
        bright_prof = _build_spectral_profile({
            "metrics": {
                "low_band_ratio": 0.45,
                "mid_band_ratio": 0.30,
                "high_band_ratio": 0.25,
                "stereo_width": 0.03,
                "onset_density_hz": 0.8,
            }
        })
        self.assertEqual(bright_prof["balance_label"], "bright-thin")
        self.assertFalse(bright_prof["mono_hardware"])
        self.assertEqual(bright_prof["note_density_label"], "sparse")

        # 4. balanced + moderate
        bal_prof = _build_spectral_profile({
            "metrics": {
                "low_band_ratio": 0.56,
                "mid_band_ratio": 0.30,
                "high_band_ratio": 0.14,
                "stereo_width": 0.22,
                "onset_density_hz": 2.0,
            }
        })
        self.assertEqual(bal_prof["balance_label"], "balanced")
        self.assertEqual(bal_prof["note_density_label"], "moderate")


# ---------------------------------------------------------------------------
# 3. Closed-Loop Track QA (qa.py)
# ---------------------------------------------------------------------------
class TestClosedLoopTrackQA(unittest.TestCase):
    def _base_retro_recipe(self) -> dict[str, Any]:
        return {
            "id": "70-kage-cyber-ninja-8bit",
            "category": "game-retro",
            "ensemble_id": "nes-2a03-chip",
            "name": {"en": "KAGE 8-Bit", "zh-CN": "赤影战士"},
            "style": {"en": "1990 NES 2A03 8-bit chiptune ninja stage loop"},
            "instruments": {
                "lead": ["NES 2A03 50% pulse-wave lead channel"],
                "harmony": ["NES 2A03 25% square-wave arpeggios"],
                "bass": ["NES 2A03 triangle-wave bass"],
                "rhythm": ["NES 2A03 LFSR noise percussion"],
                "texture": ["dry NES chip texture"],
            },
            "mixing_post": ["authentic dry console chip acoustics"],
            "emotion": {"en": "heroic urgent 8-bit adventure"},
            "atmosphere": {"en": "rain-swept fortress stage"},
            "mode_flavor": "dorian",
            "bpm": 156,
            "keyscale": "D minor",
            "timesignature": 4,
            "duration": 16,
            "instrumental": True,
            "language": "",
            "expected_profile": {"energy": "high", "percussive": True, "stereo_wide": False, "vocal": False},
        }

    def _base_plan(self, *, bpm: int = 156, keyscale: str = "D minor", duration: float = 16.0, language: str = "zxx") -> dict[str, Any]:
        return {
            "bpm": bpm,
            "keyscale": keyscale,
            "timesignature": "4/4",
            "duration": duration,
            "language": language,
            "caption": (
                "Authentic 1990 NES 2A03 8-bit chiptune ninja stage loop featuring pulse-wave lead, "
                "square-wave arpeggios, triangle-wave bass, LFSR noise percussion, heroic dry chip acoustics"
            ),
        }

    def test_analyze_abc_melody_health_detects_old_preset70_low_pitch_diversity(self) -> None:
        health = analyze_abc_melody_health(_OLD_PRESET70_COLLAPSED_ABC, instrumental=True)
        self.assertTrue(health["checked"])
        self.assertTrue(health["collapsed"])
        self.assertEqual(health["reason"], "low_pitch_diversity")
        self.assertEqual(health["unique_pitch_classes"], 3)
        self.assertGreaterEqual(health["total_notes"], 48)
        self.assertGreaterEqual(health["consecutive_repeat_ratio"], 0.90)

    def test_analyze_abc_melody_health_detects_monotone_chug_collapse(self) -> None:
        # 5 unique pitch classes (>=4 so it bypasses low_pitch_diversity) but >=72% repeats & >=12 consecutive same pitch
        monotone_abc = (
            "X:1\nM:4/4\nL:1/16\nK:Dm\nV: Ins\n"
            "d2d2d2d2 d2d2d2d2|d2d2d2d2 d2d2d2d2|e2f2g2a2 d2d2d2d2|\n"
        )
        health = analyze_abc_melody_health(monotone_abc, instrumental=True)
        self.assertTrue(health["checked"])
        self.assertTrue(health["collapsed"])
        self.assertEqual(health["reason"], "monotone_chug_collapse")
        self.assertGreaterEqual(health["unique_pitch_classes"], 4)
        self.assertGreaterEqual(health["consecutive_repeat_ratio"], 0.72)
        self.assertGreaterEqual(health["max_same_pitch_run"], 12)

    def test_analyze_abc_melody_health_detects_empty_melody_voice(self) -> None:
        empty_abc = "X:1\nM:4/4\nL:1/16\nK:Dm\nV: Ins\nz16|z16|z16|z16|\n"
        health = analyze_abc_melody_health(empty_abc, instrumental=True)
        self.assertTrue(health["checked"])
        self.assertTrue(health["collapsed"])
        self.assertEqual(health["reason"], "empty_melody_voice")
        self.assertEqual(health["total_notes"], 0)

    def test_analyze_abc_melody_health_passes_rich_melody_and_octave_triad_arpeggio(self) -> None:
        rich = analyze_abc_melody_health(_RICH_MELODY_ABC, instrumental=True)
        self.assertTrue(rich["checked"])
        self.assertFalse(rich["collapsed"])
        self.assertIsNone(rich["reason"])
        self.assertGreaterEqual(rich["unique_pitch_classes"], 7)

        # Clean octave-spanning triad arpeggio: 3 pitch classes (D/F/A), >= 4 distinct pitches, 0% repeats -> PASS
        arp = analyze_abc_melody_health(_CLEAN_OCTAVE_TRIAD_ARP_ABC, instrumental=True)
        self.assertTrue(arp["checked"])
        self.assertFalse(arp["collapsed"])
        self.assertIsNone(arp["reason"])
        self.assertEqual(arp["unique_pitch_classes"], 3)
        self.assertGreaterEqual(arp["unique_pitches"], 6)
        self.assertEqual(arp["consecutive_repeat_ratio"], 0.0)

    def test_evaluate_track_collapsed_abc_fails_and_deducts_12_from_plan_adherence(self) -> None:
        with tempfile.TemporaryDirectory(prefix="v84-qa-abc-") as tmp:
            tmp_path = Path(tmp)
            wav = _make_balanced_music_wav(tmp_path / "clean_16s.wav", duration=16.0)
            empty_models = tmp_path / "models"
            empty_models.mkdir()
            recipe = self._base_retro_recipe()
            plan = self._base_plan()

            clean_res = evaluate_track(
                recipe,
                wav,
                {"plan": plan, "duration_seconds": 16.0, "score_abc": _RICH_MELODY_ABC},
                models_dir=empty_models,
            )
            bad_res = evaluate_track(
                recipe,
                wav,
                {"plan": plan, "duration_seconds": 16.0, "score_abc": _OLD_PRESET70_COLLAPSED_ABC},
                models_dir=empty_models,
            )

            self.assertFalse(clean_res["diagnostics"]["abc_melody"]["collapsed"])
            self.assertTrue(bad_res["diagnostics"]["abc_melody"]["collapsed"])
            self.assertFalse(bad_res["passed"])
            self.assertAlmostEqual(
                clean_res["breakdown"]["plan_adherence"] - bad_res["breakdown"]["plan_adherence"],
                12.0,
                places=1,
            )
            self.assertTrue(any("ABC melody collapse" in iss for iss in bad_res["issues"]))

    def test_evaluate_track_melody_first_retro_sub_bass_bloat_deducts_4_5(self) -> None:
        with tempfile.TemporaryDirectory(prefix="v84-qa-sub-") as tmp:
            tmp_path = Path(tmp)
            bal_wav = _make_balanced_music_wav(tmp_path / "bal_16s.wav", duration=16.0, sub_heavy=False)
            sub_wav = _make_balanced_music_wav(tmp_path / "sub_16s.wav", duration=16.0, sub_heavy=True)
            empty_models = tmp_path / "models"
            empty_models.mkdir()
            recipe = self._base_retro_recipe()
            plan = self._base_plan()

            bal_res = evaluate_track(recipe, bal_wav, {"plan": plan, "duration_seconds": 16.0}, models_dir=empty_models)
            sub_res = evaluate_track(recipe, sub_wav, {"plan": plan, "duration_seconds": 16.0}, models_dir=empty_models)

            self.assertGreater(sub_res["audio_metrics"]["spectral_low"], 0.72)
            self.assertLess(sub_res["audio_metrics"]["spectral_mid"], 0.24)
            self.assertEqual(bal_res["diagnostics"]["spectral_bands"]["status"], "ok")
            self.assertEqual(sub_res["diagnostics"]["spectral_bands"]["status"], "sub_bass_bloat")
            self.assertAlmostEqual(
                bal_res["breakdown"]["acoustic_profile"] - sub_res["breakdown"]["acoustic_profile"],
                4.5,
                places=1,
            )
            self.assertTrue(any("Spectral sub-bass bloat" in iss for iss in sub_res["issues"]))

            # Bass-heavy dark-synth / analog-synth-rig track must NOT trigger sub_bass_bloat
            dark_recipe = dict(recipe)
            dark_recipe["category"] = "game-bgm"
            dark_recipe["ensemble_id"] = "analog-synth-rig"
            dark_recipe["style"] = {"en": "Dark cyberpunk tactical sub-bass synth"}
            dark_res = evaluate_track(dark_recipe, sub_wav, {"plan": plan, "duration_seconds": 16.0}, models_dir=empty_models)
            self.assertEqual(dark_res["diagnostics"]["spectral_bands"]["status"], "ok")

    def _run_with_mock_onnx(
        self,
        recipe: dict[str, Any],
        wav: Path,
        plan: dict[str, Any],
        mock_tagger_payload: dict[str, Any],
    ) -> dict[str, Any]:
        ready_status = {
            "onnx_ready": True,
            "runtime_ready": True,
            "model_path": "/fake/panns_mnv2.onnx",
            "provider": "onnx-panns",
            "model_size_mb": 20,
        }
        with (
            mock.patch("tape_deck.audio_tagger.get_tagger_status", return_value=ready_status),
            mock.patch("tape_deck.audio_tagger.tag_audio_instruments", return_value=mock_tagger_payload),
        ):
            return evaluate_track(recipe, wav, {"plan": plan, "duration_seconds": 16.0})

    def test_evaluate_track_onnx_audit_check_a_retro_dubstep_drift(self) -> None:
        with tempfile.TemporaryDirectory(prefix="v84-qa-onnx-a-") as tmp:
            wav = _make_balanced_music_wav(Path(tmp) / "retro.wav", duration=16.0)
            recipe = self._base_retro_recipe()
            plan = self._base_plan()

            clean_tagger = {
                "engine": "onnx-panns",
                "genres": [{"key": "video-game", "confidence": 0.42}],
                "vocals": {"has_vocals": False, "confidence": 0.02, "label": None, "profile": None},
            }
            drift_tagger = {
                "engine": "onnx-panns",
                "genres": [
                    {"key": "electronic", "confidence": 0.45},
                    {"key": "dubstep", "confidence": 0.24},
                    {"key": "video-game", "confidence": 0.07},
                ],
                "vocals": {"has_vocals": False, "confidence": 0.02, "label": None, "profile": None},
            }
            clean = self._run_with_mock_onnx(recipe, wav, plan, clean_tagger)
            drift = self._run_with_mock_onnx(recipe, wav, plan, drift_tagger)

            self.assertIsNone(clean["diagnostics"]["onnx_audit"]["mismatch"])
            self.assertEqual(drift["diagnostics"]["onnx_audit"]["mismatch"], "retro_chip_dubstep_drift")
            self.assertAlmostEqual(
                clean["breakdown"]["semantic_alignment"] - drift["breakdown"]["semantic_alignment"],
                8.0,
                places=1,
            )
            self.assertTrue(any("dubstep" in iss.lower() for iss in drift["issues"]))

    def test_evaluate_track_onnx_audit_check_b_acoustic_folk_edm_drift(self) -> None:
        with tempfile.TemporaryDirectory(prefix="v84-qa-onnx-b-") as tmp:
            wav = _make_balanced_music_wav(Path(tmp) / "folk.wav", duration=16.0)
            folk_recipe = {
                "id": "50-nordic-skaldic-folk",
                "category": "world-folk",
                "ensemble_id": "nordic-world-folk",
                "name": {"en": "Nordic Skaldic Folk", "zh-CN": "北欧民谣"},
                "style": {"en": "Authentic acoustic Nordic folk ensemble in wooden hall"},
                "instruments": {
                    "lead": ["bowed tagelharpa"],
                    "harmony": ["wooden kravik lyre"],
                    "bass": ["acoustic bowed cello drone"],
                    "rhythm": ["shamanic frame drum"],
                    "texture": ["warm wooden room air"],
                },
                "mixing_post": ["natural acoustic wooden hall"],
                "emotion": {"en": "ancient solemn folk"},
                "atmosphere": {"en": "misty fjord hall"},
                "mode_flavor": "dorian",
                "bpm": 112,
                "keyscale": "D minor",
                "timesignature": 4,
                "duration": 16,
                "instrumental": True,
                "language": "",
                "expected_profile": {"energy": "medium", "percussive": True, "stereo_wide": True, "vocal": False},
            }
            folk_plan = self._base_plan(bpm=112, keyscale="D minor", duration=16.0, language="zxx")
            folk_plan["caption"] = "Acoustic Nordic folk with tagelharpa, kravik lyre, frame drum, wooden hall"

            clean_tagger = {
                "engine": "onnx-panns",
                "genres": [{"key": "folk", "confidence": 0.35}, {"key": "traditional", "confidence": 0.22}],
                "vocals": {"has_vocals": False, "confidence": 0.01, "label": None, "profile": None},
            }
            edm_tagger = {
                "engine": "onnx-panns",
                "genres": [{"key": "edm", "confidence": 0.36}, {"key": "electronic", "confidence": 0.31}],
                "vocals": {"has_vocals": False, "confidence": 0.01, "label": None, "profile": None},
            }
            clean = self._run_with_mock_onnx(folk_recipe, wav, folk_plan, clean_tagger)
            drift = self._run_with_mock_onnx(folk_recipe, wav, folk_plan, edm_tagger)

            self.assertIsNone(clean["diagnostics"]["onnx_audit"]["mismatch"])
            self.assertEqual(drift["diagnostics"]["onnx_audit"]["mismatch"], "acoustic_electronic_drift")
            self.assertAlmostEqual(
                clean["breakdown"]["semantic_alignment"] - drift["breakdown"]["semantic_alignment"],
                8.0,
                places=1,
            )
            self.assertTrue(any("electronic/edm" in iss.lower() for iss in drift["issues"]))

    def test_evaluate_track_onnx_audit_check_c_missing_and_unwanted_vocals(self) -> None:
        with tempfile.TemporaryDirectory(prefix="v84-qa-onnx-c-") as tmp:
            wav = _make_balanced_music_wav(Path(tmp) / "track.wav", duration=16.0)

            # C1: Vocal track with near-zero vocal presence -> missing_vocals (-6.0)
            vocal_recipe = self._base_retro_recipe()
            vocal_recipe["instrumental"] = False
            vocal_recipe["language"] = "en"
            vocal_recipe["category"] = "pop-ballad"
            vocal_recipe["ensemble_id"] = "modern-pop-band"
            vocal_plan = self._base_plan(language="en")

            with_vox = self._run_with_mock_onnx(
                vocal_recipe,
                wav,
                vocal_plan,
                {
                    "engine": "onnx-panns",
                    "genres": [{"key": "pop", "confidence": 0.40}],
                    "vocals": {"has_vocals": True, "confidence": 0.45, "label": "female-singing", "profile": None},
                },
            )
            missing_vox = self._run_with_mock_onnx(
                vocal_recipe,
                wav,
                vocal_plan,
                {
                    "engine": "onnx-panns",
                    "genres": [{"key": "pop", "confidence": 0.40}],
                    "vocals": {"has_vocals": False, "confidence": 0.03, "label": None, "profile": None},
                },
            )
            self.assertIsNone(with_vox["diagnostics"]["onnx_audit"]["mismatch"])
            self.assertEqual(missing_vox["diagnostics"]["onnx_audit"]["mismatch"], "missing_vocals")
            self.assertAlmostEqual(
                with_vox["breakdown"]["semantic_alignment"] - missing_vox["breakdown"]["semantic_alignment"],
                6.0,
                places=1,
            )
            self.assertTrue(any("near-zero singing vocal presence" in iss for iss in missing_vox["issues"]))

            # C2: Instrumental track with strong unwanted vocals (>= 0.28) -> unwanted_vocals (-6.0)
            inst_recipe = self._base_retro_recipe()
            inst_plan = self._base_plan(language="zxx")
            clean_inst = self._run_with_mock_onnx(
                inst_recipe,
                wav,
                inst_plan,
                {
                    "engine": "onnx-panns",
                    "genres": [{"key": "video-game", "confidence": 0.35}],
                    "vocals": {"has_vocals": False, "confidence": 0.04, "label": None, "profile": None},
                },
            )
            unwanted_vox = self._run_with_mock_onnx(
                inst_recipe,
                wav,
                inst_plan,
                {
                    "engine": "onnx-panns",
                    "genres": [{"key": "video-game", "confidence": 0.35}],
                    "vocals": {"has_vocals": True, "confidence": 0.38, "label": "singing", "profile": None},
                },
            )
            self.assertIsNone(clean_inst["diagnostics"]["onnx_audit"]["mismatch"])
            self.assertEqual(unwanted_vox["diagnostics"]["onnx_audit"]["mismatch"], "unwanted_vocals")
            self.assertAlmostEqual(
                clean_inst["breakdown"]["semantic_alignment"] - unwanted_vox["breakdown"]["semantic_alignment"],
                6.0,
                places=1,
            )
            self.assertTrue(any("unintended vocals" in iss for iss in unwanted_vox["issues"]))

    def test_evaluate_track_record_qa_preserves_4key_breakdown_7key_metrics_and_diagnostics(self) -> None:
        with tempfile.TemporaryDirectory(prefix="v84-qa-record-") as tmp:
            tmp_path = Path(tmp)
            wav = _make_balanced_music_wav(tmp_path / "rec_16s.wav", duration=16.0)
            empty_models = tmp_path / "models"
            empty_models.mkdir()

            track = {
                "id": "trk-v84-contract",
                "title": "KAGE Contract Test",
                "template_id": "70-kage-cyber-ninja-8bit",
                "audio_path": str(wav),
                "creation_mode": "instrumental",
                "bpm": 156,
                "keyscale": "D minor",
                "timesignature": "4/4",
                "duration": 16,
                "duration_seconds": 16.0,
                "instrumental": True,
                "score_abc": _RICH_MELODY_ABC,
                "plan": self._base_plan(),
            }
            card = evaluate_track_record_qa(track, models_dir=empty_models)
            self.assertIsNotNone(card)
            assert card is not None
            self.assertEqual(card["kind"], "music")
            self.assertEqual(
                set(card["breakdown"].keys()),
                {"plan_adherence", "audio_fidelity", "semantic_alignment", "acoustic_profile"},
            )
            self.assertEqual(
                set(card["metrics"].keys()),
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
            self.assertIn("diagnostics", card)
            self.assertEqual(
                set(card["diagnostics"].keys()),
                {"abc_melody", "spectral_bands", "onnx_audit", "modal_fit", "hardware_purity"},
            )
            self.assertFalse(card["diagnostics"]["abc_melody"]["collapsed"])

            # Verify collapsed score_abc also propagates through evaluate_track_record_qa
            bad_track = dict(track)
            bad_track["score_abc"] = _OLD_PRESET70_COLLAPSED_ABC
            bad_card = evaluate_track_record_qa(bad_track, models_dir=empty_models)
            self.assertIsNotNone(bad_card)
            assert bad_card is not None
            self.assertFalse(bad_card["passed"])
            self.assertTrue(bad_card["diagnostics"]["abc_melody"]["collapsed"])
            self.assertAlmostEqual(
                card["breakdown"]["plan_adherence"] - bad_card["breakdown"]["plan_adherence"],
                12.0,
                places=1,
            )


# ---------------------------------------------------------------------------
# 4. Static Prompt-Trap Linter (qa_gate.py) & Updated Preset #70 Invariants
# ---------------------------------------------------------------------------
class TestStaticPromptTrapLinterAndPreset70(unittest.TestCase):
    def test_lint_warns_negative_electronic_trap_in_acoustic_folk(self) -> None:
        clean_prompt = (
            "Authentic acoustic Slavic folk ensemble with bowed fiddle, wooden lyre, "
            "and hand frame drum in a warm wooden hall"
        )
        trap_prompt = clean_prompt + ", zero electronic synths"

        clean_res = lint_prompt_and_recipe(clean_prompt, duration=45, creation_mode="instrumental", bpm=118)
        trap_res = lint_prompt_and_recipe(trap_prompt, duration=45, creation_mode="instrumental", bpm=118)

        self.assertEqual(clean_res["score"], 100.0)
        self.assertEqual(clean_res["warnings"], [])
        self.assertAlmostEqual(clean_res["score"] - trap_res["score"], 6.0, places=1)
        self.assertTrue(any("negative electronic phrasing" in w.lower() for w in trap_res["warnings"]))

    def test_lint_warns_modern_drift_buzzwords_in_dry_nes_2a03(self) -> None:
        base_nes = (
            "Authentic locked dry NES 2A03 8-bit chiptune stage loop with 50% pulse-wave lead, "
            "triangle-wave bass, and LFSR noise percussion"
        )
        clean_res = lint_prompt_and_recipe(base_nes, duration=55, creation_mode="instrumental", bpm=156)
        self.assertEqual(clean_res["score"], 100.0)
        self.assertEqual(clean_res["warnings"], [])

        for buzzword in ("cyber-ninja", "neon", "duty-cycle sweeps"):
            with self.subTest(buzzword=buzzword):
                polluted = f"{base_nes} with {buzzword} atmosphere"
                res = lint_prompt_and_recipe(polluted, duration=55, creation_mode="instrumental", bpm=156)
                self.assertAlmostEqual(clean_res["score"] - res["score"], 6.0, places=1)
                self.assertTrue(
                    any("modern electronic drift buzzwords" in w.lower() for w in res["warnings"]),
                    f"Expected retro buzzword warning for {buzzword!r}, got {res['warnings']!r}",
                )

    def test_lint_hard_fails_collapsed_score_abc(self) -> None:
        prompt = (
            "Authentic locked dry NES 2A03 8-bit chiptune stage loop with 50% pulse-wave lead, "
            "triangle-wave bass, and LFSR noise percussion"
        )
        clean_res = lint_prompt_and_recipe(
            prompt,
            duration=None,
            creation_mode="instrumental",
            bpm=156,
            keyscale="D minor",
            timesignature=4,
            score_abc=_RICH_MELODY_ABC,
        )
        res = lint_prompt_and_recipe(
            prompt,
            duration=None,
            creation_mode="instrumental",
            bpm=156,
            keyscale="D minor",
            timesignature=4,
            score_abc=_OLD_PRESET70_COLLAPSED_ABC,
        )
        self.assertTrue(clean_res["passed"])
        self.assertEqual(clean_res["score"], 100.0)
        self.assertFalse(res["passed"])
        self.assertEqual(res["score"], 75.0)
        self.assertAlmostEqual(clean_res["score"] - res["score"], 25.0, places=1)
        self.assertTrue(any("ABC melody collapse" in iss for iss in res["issues"]))

    def test_preset_70_kage_invariants_and_clean_lint_100(self) -> None:
        preset = PRESET_BY_ID["70-kage-cyber-ninja-8bit"]
        self.assertEqual(preset["bpm"], 156)
        self.assertEqual(preset["keyscale"], "D minor")
        self.assertEqual(preset["mode_flavor"], "dorian")
        self.assertIs(preset["lock_plan_caption"], True)
        self.assertAlmostEqual(float(preset["loop_penalty"]), 1.20, places=2)

        compiled = compile_musician_recipe(preset, prompt_lang="en")
        prompt_en = compiled["prompt_en"]
        prompt_low = prompt_en.lower()
        for forbidden in ("cyber", "neon", "dubstep", "sweeps"):
            self.assertNotIn(
                forbidden,
                prompt_low,
                f"Preset #70 compiled prompt must not contain '{forbidden}': {prompt_en}",
            )

        opts = compiled["engine_options"]
        lint_res = lint_prompt_and_recipe(
            prompt_en,
            lyrics=opts["lyrics"],
            duration=float(preset["duration"]),
            creation_mode=str(preset.get("creation_mode") or "instrumental"),
            bpm=opts.get("bpm"),
            keyscale=opts.get("keyscale"),
            timesignature=opts.get("timesignature"),
            score_abc=str(opts.get("score") or ""),
        )
        self.assertEqual(lint_res["score"], 100.0)
        self.assertEqual(lint_res["warnings"], [])
        self.assertEqual(lint_res["issues"], [])
        self.assertTrue(lint_res["passed"])


if __name__ == "__main__":
    unittest.main()
