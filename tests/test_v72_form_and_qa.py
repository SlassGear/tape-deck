"""Unit tests for V7.2 score-only composition, Vocal->Ins workflow, loop mode, auto QA, and CLI."""

from __future__ import annotations

import http.server
import io
import json
import math
import struct
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
import wave
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tape_deck.cli import _cmd_musician, build_parser, main as cli_main
from tape_deck.client import AceMusicError, AceMusicManager, GenerationResult, ProjectPaths
from tape_deck.musician import PRESET_BY_ID, compile_musician_recipe
from tape_deck.qa import _infer_expected_profile_from_text, _scale_chroma_energy, evaluate_track_record_qa
from tape_deck.score_transfer import (
    build_instrumental_render_prompt,
    build_vocal_draft_prompt,
    has_vocal_melody,
)
from tape_deck.sfx import evaluate_sfx_track
from tape_deck.worker import StudioWorker


SAMPLE_DRAFT_LYRICS = """[intro]

[verse]
Golden dusk along the avenue
Quiet footsteps drifting into blue

[chorus]
Hold the melody and let it climb
Carry every phrase across the time

[bridge]
Pause beneath the lanterns glowing bright
Turn the harmony into the night

[chorus]
Hold the melody and let it climb
Carry every phrase across the time

[outro]
Softly fading into evening light
"""

SAMPLE_SIX_SECTION_ABC = """X:1
T:
M:4/4
L:1/16
Q:1/4=116
V: Vocal clef=treble name="Vocal Melody" snm="Vocal"
V: Ins clef=treble name="Ins Melody" snm="Inst."
K:C
% intro
V: Vocal
"C"z16|"G"z16|
V: Ins
c4e4g4c'4|b4g4d4B4|
% verse
V: Vocal
"Am"A4c4e4d4|"F"c4A4F8|
w: gold-en dusk a-long the way
V: Ins
A,8E8|F,8C8|
% chorus
V: Vocal
"C"g4e4c4e4|"G"d4B4G8|
w: hold the mel-o-dy high
V: Ins
C,8G,8|G,8D8|
% bridge
V: Vocal
"Dm"f4e4d4c4|"E7"B4^G4E8|
w: pause be-neath the night
V: Ins
D,8A,8|E,8B,8|
% chorus
V: Vocal
"C"g4a4g4e4|"G"d4e4d8|
w: hold the mel-o-dy high
V: Ins
C,8G,8|G,8D8|
% outro
V: Vocal
"F"c4A4"G"B4d4|"C"c16|
w: soft-ly fad-ing out
V: Ins
F,8G,8|C,16|
"""


def _write_stereo_test_wav(dest: Path, *, duration: float = 3.0, sr: int = 44100, sfx: bool = False) -> Path:
    """Create a real stereo 16-bit PCM WAV with realistic stereo width, transients, and loudness."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    n_frames = int(sr * duration)
    buf = bytearray()
    for i in range(n_frames):
        t = i / sr
        if sfx:
            env = math.exp(-t * 2.2) * min(1.0, i / max(1, int(sr * 0.01)))
            left = env * (0.65 * math.sin(2 * math.pi * 110.0 * t) + 0.25 * math.sin(2 * math.pi * 340.0 * t))
            right = env * (0.60 * math.sin(2 * math.pi * 115.0 * t + 0.4) + 0.28 * math.sin(2 * math.pi * 410.0 * t))
        else:
            beat = (t * 2.0) % 1.0
            pulse = 0.45 + 0.55 * math.exp(-beat * 6.0)
            env = min(1.0, i / max(1, int(sr * 0.03))) * min(1.0, (n_frames - i) / max(1, int(sr * 0.05)))
            left = env * pulse * (
                0.36 * math.sin(2 * math.pi * 261.63 * t)
                + 0.24 * math.sin(2 * math.pi * 329.63 * t)
                + 0.16 * math.sin(2 * math.pi * 523.25 * t)
            )
            right = env * pulse * (
                0.32 * math.sin(2 * math.pi * 261.63 * t + 0.7)
                + 0.26 * math.sin(2 * math.pi * 392.00 * t + 0.3)
                + 0.18 * math.sin(2 * math.pi * 659.25 * t)
            )
        li = max(-32767, min(32767, int(left * 26000)))
        ri = max(-32767, min(32767, int(right * 26000)))
        buf.extend(struct.pack("<hh", li, ri))
    with wave.open(str(dest), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(buf))
    return dest


class _MockScoreOnlyState:
    def __init__(self) -> None:
        self.session_bodies: list[dict[str, Any]] = []
        self.stop_calls: list[str] = []
        self.cancel_calls: list[str] = []
        self.post_score_calls: list[str] = []
        self.get_visuals_calls: list[str] = []
        # "events" | "score_endpoint" | "visuals_endpoint" | "score_bad_json_then_visuals" | "empty" | "stall"
        self.mode: str = "events"
        self.poll_count: int = 0


def _make_score_only_handler(state: _MockScoreOnlyState):
    class MockScoreOnlyHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, code: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path == "/api/identity":
                self._send_json(200, {"name": "acemusic", "version": "0.4.1"})
                return
            if path == "/api/info":
                self._send_json(200, {"readiness": "ready", "busy": False, "queued": [], "running": []})
                return
            if path == "/api/launch":
                self._send_json(200, {"pid": 9001})
                return

            if path.startswith("/api/sessions/") and path.endswith("/events"):
                state.poll_count += 1
                if state.mode == "stall":
                    self._send_json(200, {"status": "running", "events": []})
                    return
                if state.mode == "events":
                    self._send_json(
                        200,
                        {
                            "status": "complete",
                            "events": [
                                {"seq": 1, "event": "lm_progress", "stage": "plan"},
                                {
                                    "seq": 2,
                                    "event": "metadata",
                                    "metadata": {
                                        "bpm": 116,
                                        "keyscale": "C major",
                                        "timesignature": 4,
                                        "duration": 60,
                                        "language": "en",
                                        "caption": "Bright city-pop vocal draft",
                                    },
                                },
                                {"seq": 3, "event": "lm_progress", "stage": "abc"},
                                {"seq": 4, "event": "abc_final", "text": SAMPLE_SIX_SECTION_ABC},
                            ],
                        },
                    )
                    return
                if state.mode in ("score_endpoint", "visuals_endpoint", "score_bad_json_then_visuals"):
                    self._send_json(
                        200,
                        {
                            "status": "complete",
                            "events": [
                                {
                                    "seq": 1,
                                    "event": "metadata",
                                    "metadata": {"bpm": 116, "keyscale": "C major"},
                                }
                            ],
                        },
                    )
                    return
                if state.mode == "empty":
                    self._send_json(200, {"status": "complete", "events": []})
                    return

            if path.startswith("/api/sessions/") and path.endswith("/visuals"):
                sid = urllib.parse.unquote(path[len("/api/sessions/") : -len("/visuals")])
                state.get_visuals_calls.append(sid)
                if state.mode in ("visuals_endpoint", "score_bad_json_then_visuals"):
                    self._send_json(200, {"score_abc": SAMPLE_SIX_SECTION_ABC})
                else:
                    self._send_json(200, {})
                return

            if path.startswith("/api/sessions/") and path.count("/") == 3:
                self._send_json(200, {"id": path.rsplit("/", 1)[-1], "status": "complete"})
                return

            self._send_json(404, {"error": f"Not found: {path}"})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length > 0 else b""
            body = json.loads(raw.decode("utf-8")) if raw else {}

            if path == "/api/sessions":
                state.session_bodies.append(body)
                self._send_json(
                    200,
                    {"id": "score_only_001", "status": "running", "options": {"seed": body.get("seed", 42)}},
                )
                return

            if path.startswith("/api/sessions/") and path.endswith("/score"):
                sid = urllib.parse.unquote(path[len("/api/sessions/") : -len("/score")])
                state.post_score_calls.append(sid)
                if state.mode == "score_endpoint":
                    self._send_json(200, {"abc": SAMPLE_SIX_SECTION_ABC})
                elif state.mode == "score_bad_json_then_visuals":
                    bad = b"{not-valid-json"
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(bad)))
                    self.end_headers()
                    self.wfile.write(bad)
                else:
                    self._send_json(404, {"error": "score endpoint unavailable"})
                return

            if path.startswith("/api/sessions/") and path.endswith("/stop"):
                sid = urllib.parse.unquote(path[len("/api/sessions/") : -len("/stop")])
                state.stop_calls.append(sid)
                self._send_json(200, {"status": "stopped"})
                return

            if path.startswith("/api/sessions/") and path.endswith("/cancel"):
                sid = urllib.parse.unquote(path[len("/api/sessions/") : -len("/cancel")])
                state.cancel_calls.append(sid)
                self._send_json(404, {"error": "Not found"})
                return

            self._send_json(404, {"error": f"Not found: {path}"})

    return MockScoreOnlyHandler


class TestComposeScoreOnlyHTTP(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="td-v72-http-")
        self.root = Path(self._tmp.name)
        self.state = _MockScoreOnlyState()
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _make_score_only_handler(self.state))
        self.port = self.server.server_address[1]
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self._thread.start()
        self.mgr = AceMusicManager(
            paths=ProjectPaths.discover(root=self.root),
            host=f"http://127.0.0.1:{self.port}",
        )

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self._thread.join(timeout=5.0)
        self._tmp.cleanup()

    def test_compose_score_only_sends_abc_true_music_false_and_extracts_artifacts(self) -> None:
        events_seen: list[dict[str, Any]] = []
        res = self.mgr.compose_score_only(
            caption="Warm Japanese city-pop vocal draft",
            lyrics=SAMPLE_DRAFT_LYRICS,
            duration=60.0,
            bpm=116,
            keyscale="C major",
            timesignature=4,
            language="en",
            seed=1234,
            sampling={"music": {"temperature": 0.95}},
            plan_caption="Locked city-pop plan caption",
            plan_caption_prompt=True,
            auto_start=False,
            progress_cb=events_seen.append,
        )

        self.assertEqual(len(self.state.session_bodies), 1)
        body = self.state.session_bodies[0]
        self.assertIs(body["abc"], True)
        self.assertIs(body["music"], False)
        self.assertEqual(body["bpm"], 116)
        self.assertEqual(body["keyscale"], "C major")
        self.assertEqual(body["language"], "en")
        self.assertEqual(body["seed"], 1234)
        self.assertEqual(body["plan_caption"], "Locked city-pop plan caption")
        self.assertIs(body["plan_caption_prompt"], True)

        self.assertEqual(res["session_id"], "score_only_001")
        self.assertEqual(res["plan"]["bpm"], 116)
        self.assertIn("V: Vocal", res["score_abc"])
        self.assertIsInstance(res["elapsed_seconds"], float)

        stages = [ev.get("stage") for ev in events_seen]
        self.assertIn("created", stages)
        self.assertIn("plan", stages)
        self.assertIn("score", stages)

    def test_compose_score_only_fallback_post_score_endpoint(self) -> None:
        self.state.mode = "score_endpoint"
        res = self.mgr.compose_score_only(caption="Score via POST /score fallback", auto_start=False)
        self.assertEqual(res["session_id"], "score_only_001")
        self.assertIn("V: Vocal", res["score_abc"])
        self.assertEqual(self.state.post_score_calls, ["score_only_001"])
        self.assertEqual(self.state.get_visuals_calls, [])

    def test_compose_score_only_fallback_visuals_after_bad_json(self) -> None:
        self.state.mode = "score_bad_json_then_visuals"
        res = self.mgr.compose_score_only(caption="Score via GET /visuals fallback", auto_start=False)
        self.assertEqual(res["session_id"], "score_only_001")
        self.assertIn("V: Vocal", res["score_abc"])
        self.assertEqual(self.state.post_score_calls, ["score_only_001"])
        self.assertEqual(self.state.get_visuals_calls, ["score_only_001"])

    def test_compose_score_only_cancel_calls_stop_directly_not_cancel(self) -> None:
        self.state.mode = "stall"
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(AceMusicError) as ctx:
            self.mgr.compose_score_only(
                caption="Will be cancelled immediately",
                auto_start=False,
                cancel_event=cancel,
            )
        self.assertIn("cancel", str(ctx.exception).lower())
        self.assertEqual(self.state.stop_calls, ["score_only_001"])
        self.assertEqual(self.state.cancel_calls, [])

    def test_compose_score_only_timeout_calls_stop(self) -> None:
        self.state.mode = "stall"
        with self.assertRaises(AceMusicError) as ctx:
            self.mgr.compose_score_only(
                caption="Will time out immediately",
                auto_start=False,
                timeout=0.05,
            )
        self.assertIn("timed out", str(ctx.exception).lower())
        self.assertEqual(self.state.stop_calls, ["score_only_001"])
        self.assertEqual(self.state.cancel_calls, [])

    def test_compose_score_only_missing_score_raises_acemusic_error(self) -> None:
        self.state.mode = "empty"
        with self.assertRaises(AceMusicError) as ctx:
            self.mgr.compose_score_only(caption="No score returned", auto_start=False)
        self.assertIn("no abc score", str(ctx.exception).lower())


class TestEvaluateTrackRecordQA(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="td-v72-qa-")
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_music_preset_track_qa(self) -> None:
        wav_path = _write_stereo_test_wav(self.root / "preset_music.wav", duration=4.0)
        track = {
            "id": "trk-preset-1",
            "template_id": "01-8bit-virtuoso",
            "creation_mode": "instrumental",
            "genre_key": "retro-game-8bit-16bit",
            "audio_path": str(wav_path),
            "bpm": 148,
            "keyscale": "C major",
            "timesignature": 4,
            "duration": 4.0,
            "duration_seconds": 4.0,
            "instrumental": True,
            "plan": {
                "bpm": 148,
                "keyscale": "C major",
                "timesignature": 4,
                "duration": 4.0,
                "language": "zxx",
                "caption": "Energetic 8-bit chiptune square wave pulse NES video game arcade melody",
            },
        }
        qa = evaluate_track_record_qa(track)
        self.assertIsNotNone(qa)
        assert qa is not None
        self.assertEqual(qa["kind"], "music")
        self.assertIn(qa["grade"], ("S", "A", "B", "C"))
        self.assertEqual(
            set(qa["breakdown"].keys()),
            {"plan_adherence", "audio_fidelity", "semantic_alignment", "acoustic_profile"},
        )
        self.assertEqual(
            set(qa["metrics"].keys()),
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
        self.assertIsInstance(qa["issues"], list)
        self.assertGreater(qa["total_score"], 70.0)

    def test_music_freestyle_composition_without_preset_qa(self) -> None:
        wav_path = _write_stereo_test_wav(self.root / "freestyle_music.wav", duration=4.0)
        track = {
            "id": "trk-free-1",
            "template_id": None,
            "creation_mode": "instrumental",
            "genre_key": "custom",
            "audio_path": str(wav_path),
            "prompt": "Warm jazz trio with Rhodes piano, upright bass, and brushed drums",
            "bpm": 110,
            "keyscale": "C major",
            "timesignature": 4,
            "duration": 4.0,
            "duration_seconds": 4.0,
            "instrumental": True,
            "plan": {
                "bpm": 110,
                "keyscale": "C major",
                "timesignature": 4,
                "duration": 4.0,
                "language": "zxx",
                "caption": "Warm studio jazz trio featuring Rhodes piano, upright bass, and brushed drums",
            },
        }
        recipe_payload = {
            "version": 1,
            "composition": {
                "styleEn": "Warm jazz trio",
                "freePrompt": "Cozy midnight club groove",
                "bpm": 110,
                "keyscale": "C major",
                "timesignature": 4,
                "duration": 4.0,
                "instrumental": True,
                "globalBlocks": [
                    {"kind": "instrument", "role": "lead", "value": "Rhodes electric piano", "enabled": True},
                    {"kind": "instrument", "role": "bass", "value": "upright bass", "enabled": True},
                    {"kind": "mixing", "value": "warm analog tape", "enabled": True},
                ],
                "stages": [
                    {
                        "tag": "Chorus",
                        "enabled": True,
                        "blocks": [{"kind": "instrument", "role": "rhythm", "value": "brushed drums", "enabled": True}],
                    }
                ],
            },
        }
        qa = evaluate_track_record_qa(track, recipe_payload)
        self.assertIsNotNone(qa)
        assert qa is not None
        self.assertEqual(qa["kind"], "music")
        self.assertEqual(
            set(qa["breakdown"].keys()),
            {"plan_adherence", "audio_fidelity", "semantic_alignment", "acoustic_profile"},
        )
        self.assertGreater(qa["breakdown"]["semantic_alignment"], 10.0)

    def test_sfx_track_qa(self) -> None:
        wav_path = _write_stereo_test_wav(self.root / "impact_sfx.wav", duration=2.5, sfx=True)
        track = {
            "id": "trk-sfx-1",
            "creation_mode": "sfx",
            "genre_key": "sfx-cinema-film",
            "audio_path": str(wav_path),
            "duration": 2.5,
            "duration_seconds": 2.5,
            "plan": {},
        }
        qa = evaluate_track_record_qa(track)
        self.assertIsNotNone(qa)
        assert qa is not None
        self.assertEqual(qa["kind"], "sfx")
        self.assertIn(qa["grade"], ("S", "A", "B", "C"))
        self.assertEqual(
            set(qa["breakdown"].keys()),
            {"duration_fit", "signal_quality", "spectral_fit", "envelope_fit"},
        )
        self.assertEqual(
            set(qa["metrics"].keys()),
            {"rms_dbfs", "peak_dbfs", "clipped_ratio", "duration_seconds", "spectral_centroid_hz"},
        )
        self.assertIsInstance(qa["passed"], bool)
        self.assertGreaterEqual(qa["total_score"], 90.0)
        self.assertTrue(qa["passed"])

    def test_sfx_threshold_90_and_clipped_ratio_issue(self) -> None:
        # Build heavily clipped SFX WAV with duration slightly over target -> score < 90, clipped_ratio > 0.02
        dest = self.root / "clipped_sfx.wav"
        sr = 44100
        n_frames = int(sr * 3.8)
        buf = bytearray()
        for i in range(n_frames):
            val = 32767 if (i % 100) < 50 else -32767
            buf.extend(struct.pack("<hh", val, val))
        with wave.open(str(dest), "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(bytes(buf))

        qa = evaluate_track_record_qa(
            {
                "id": "trk-sfx-clip",
                "creation_mode": "sfx",
                "genre_key": "sfx-cinema-film",
                "audio_path": str(dest),
                "duration": 2.5,
                "duration_seconds": 3.8,
                "plan": {},
            }
        )
        self.assertIsNotNone(qa)
        assert qa is not None
        self.assertLess(qa["total_score"], 90.0)
        self.assertGreaterEqual(qa["total_score"], 80.0)
        self.assertFalse(qa["passed"])
        self.assertGreater(qa["metrics"]["clipped_ratio"], 0.02)
        self.assertTrue(any("clipped_ratio" in msg for msg in qa["issues"]))

    def test_zero_frame_wav_guarded_cleanly(self) -> None:
        zero_wav = self.root / "zero_frames.wav"
        with wave.open(str(zero_wav), "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(44100)
            wf.writeframes(b"")
        res = evaluate_sfx_track({"id": "z", "duration": 2.0}, zero_wav)
        self.assertFalse(res["passed"])
        self.assertEqual(res.get("error"), "invalid_audio")
        self.assertIsNone(
            evaluate_track_record_qa(
                {"id": "trk-zero", "creation_mode": "sfx", "audio_path": str(zero_wav), "duration": 2.0}
            )
        )

    def test_duration_omitted_does_not_mask_drift_or_fake_30s_penalty(self) -> None:
        wav_path = _write_stereo_test_wav(self.root / "short_music.wav", duration=4.0)
        # 1. Preset track with duration omitted keeps preset's 30s target (does NOT mask drift with duration_seconds=4.0)
        qa_preset = evaluate_track_record_qa(
            {
                "id": "trk-preset-nodur",
                "template_id": "01-8bit-virtuoso",
                "creation_mode": "instrumental",
                "genre_key": "game-retro",
                "audio_path": str(wav_path),
                "duration_seconds": 4.0,
                "bpm": 132,
                "keyscale": "C major",
                "timesignature": 4,
                "instrumental": True,
                "plan": {"bpm": 132, "keyscale": "C major", "timesignature": 4, "language": "zxx", "caption": "8-bit chiptune"},
            }
        )
        self.assertIsNotNone(qa_preset)
        assert qa_preset is not None
        self.assertTrue(any("duration drift" in iss.lower() for iss in qa_preset["issues"]))

        # 2. Freestyle track with no planned duration and no plan.duration scores duration neutrally (no fake 30s drift!)
        qa_free = evaluate_track_record_qa(
            {
                "id": "trk-free-nodur",
                "creation_mode": "instrumental",
                "genre_key": "custom",
                "audio_path": str(wav_path),
                "prompt": "Warm piano solo",
                "duration_seconds": 4.0,
                "bpm": 100,
                "keyscale": "C major",
                "timesignature": 4,
                "instrumental": True,
                "plan": {"bpm": 100, "keyscale": "C major", "timesignature": 4, "language": "zxx", "caption": "Warm piano solo"},
            }
        )
        self.assertIsNotNone(qa_free)
        assert qa_free is not None
        self.assertFalse(any("duration drift" in iss.lower() for iss in qa_free["issues"]))

    def test_scale_chroma_energy_clamp_and_percussive_drumless_guard(self) -> None:
        self.assertEqual(_scale_chroma_energy([0.5] * 12, "C major"), 1.0)
        self.assertEqual(_scale_chroma_energy([-0.2] * 12, "C major"), 0.0)
        prof = _infer_expected_profile_from_text(
            "Atmospheric synth drone",
            {"lead": ["pad"], "rhythm": ["no drums, drumless free-flowing ambience"]},
            instrumental=True,
        )
        self.assertFalse(prof["percussive"])

    def test_missing_or_corrupt_audio_returns_none_safely(self) -> None:
        self.assertIsNone(evaluate_track_record_qa({"audio_path": str(self.root / "nonexistent.wav")}))
        corrupt = self.root / "corrupt.wav"
        corrupt.write_bytes(b"not-a-valid-wav-file")
        self.assertIsNone(evaluate_track_record_qa({"audio_path": str(corrupt)}))
        self.assertIsNone(evaluate_track_record_qa({}))


class TestWorkerFormTransferAndAutoQA(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="td-v72-worker-")
        self.root = Path(self._tmp.name)
        self.worker = StudioWorker(home_dir=self.root, fixture_mode=True)

    def tearDown(self) -> None:
        self.worker.shutdown()
        self._tmp.cleanup()

    def _wait_idle(self, timeout: float = 15.0) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            st = self.worker.state()
            if not st["busy"]:
                return st
            time.sleep(0.05)
        self.fail("Timed out waiting for StudioWorker fixture jobs to finish")

    def test_vocal_score_transfer_fast_path_without_vocal_ref(self) -> None:
        self.worker.handle(
            "track.generate",
            {
                "title": "City Pop Form Transfer",
                "prompt": "Bright 1980s city-pop funk with lead vocals, slap bass, brass section",
                "creation_mode": "instrumental",
                "instrumental_strategy": "vocal-score-transfer",
                "draft_lyrics": SAMPLE_DRAFT_LYRICS,
                "keep_vocal_reference": False,
                "duration": 4,
                "bpm": 116,
                "keyscale": "C major",
                "take_count": 1,
            },
        )
        st = self._wait_idle()
        self.assertEqual(len(st["tracks"]), 1)
        trk = st["tracks"][0]
        self.assertEqual(trk["form_method"], "vocal-score-transfer")
        self.assertNotIn("source_vocal_track_id", trk)
        self.assertTrue(trk["instrumental"])
        self.assertEqual(trk["lyrics"], "")
        self.assertIn("purely instrumental, no vocals", trk["prompt"].lower())
        self.assertNotIn("lead vocals", trk["prompt"].lower())
        self.assertIsNotNone(trk.get("score_abc"))
        self.assertFalse(has_vocal_melody(trk["score_abc"]))

        stats = trk.get("transfer_stats")
        self.assertIsInstance(stats, dict)
        self.assertGreater(stats["moved"], 0)
        self.assertGreater(stats["chords_kept"], 0)
        self.assertFalse(stats["post_has_vocal"])
        self.assertEqual(len(stats["sections"]), 6)

        qa = trk.get("qa")
        self.assertIsInstance(qa, dict)
        self.assertEqual(qa["kind"], "music")
        self.assertIn("total_score", qa)

    def test_vocal_score_transfer_with_keep_vocal_reference(self) -> None:
        self.worker.handle(
            "track.generate",
            {
                "title": "Guofeng Transfer With Ref",
                "prompt": "Guofeng orchestral arrangement with dizi bamboo flute and guzheng",
                "creation_mode": "instrumental",
                "instrumental_strategy": "vocal-score-transfer",
                "draft_lyrics": "[intro]\n\n[verse]\n明月照长街\n\n[chorus]\n山海入清风\n\n[bridge]\n灯火映长空\n\n[chorus]\n山海入清风\n\n[outro]\n余音落江畔",
                "keep_vocal_reference": True,
                "duration": 4,
                "bpm": 96,
                "keyscale": "D minor",
                "take_count": 1,
            },
        )
        st = self._wait_idle()
        self.assertEqual(len(st["tracks"]), 2)
        ins_track = next(t for t in st["tracks"] if t.get("form_method") == "vocal-score-transfer")
        ref_id = ins_track.get("source_vocal_track_id")
        self.assertTrue(ref_id)
        vocal_track = next((t for t in st["tracks"] if t["id"] == ref_id), None)
        self.assertIsNotNone(vocal_track)
        assert vocal_track is not None
        self.assertEqual(vocal_track["creation_mode"], "vocal")
        self.assertFalse(vocal_track["instrumental"])
        self.assertEqual(vocal_track.get("language"), "zh")
        self.assertIsInstance(vocal_track.get("qa"), dict)
        self.assertTrue(has_vocal_melody(vocal_track["score_abc"]))

        self.assertFalse(has_vocal_melody(ins_track["score_abc"]))
        self.assertGreater(ins_track["transfer_stats"]["moved"], 0)
        self.assertIsInstance(ins_track.get("qa"), dict)

    def test_loop_mode_and_evaluate_qa_rpc(self) -> None:
        self.worker.handle(
            "track.generate",
            {
                "title": "RPG Town Loop",
                "prompt": "16-bit JRPG cozy town theme with acoustic guitar and flute",
                "creation_mode": "instrumental",
                "loop_mode": True,
                "duration": 4,
                "bpm": 108,
                "keyscale": "G major",
                "take_count": 1,
            },
        )
        st = self._wait_idle()
        trk = st["tracks"][0]
        self.assertTrue(trk["loop_mode"])
        self.assertEqual(trk["form_method"], "organic-arc")
        self.assertIsInstance(trk.get("qa"), dict)

        # Clear qa manually and re-evaluate via track.evaluateQa RPC
        tid = trk["id"]
        with self.worker._lock:
            self.worker.tracks[0]["qa"] = None
            self.worker._save_tracks()

        eval_res = self.worker.handle("track.evaluateQa", {"id": tid})
        self.assertEqual(eval_res["id"], tid)
        self.assertIsInstance(eval_res["qa"], dict)
        self.assertEqual(eval_res["qa"]["kind"], "music")
        self.assertEqual(eval_res["track"]["qa"], eval_res["qa"])

        # Verify persisted in tracks_index.json
        saved_index = json.loads((self.root / "tracks_index.json").read_text(encoding="utf-8"))
        saved_trk = next(t for t in saved_index if t["id"] == tid)
        self.assertEqual(saved_trk["qa"], eval_res["qa"])

    def test_auto_qa_populated_on_retake_replace_rerender_and_stem_mix(self) -> None:
        self.worker.handle(
            "track.generate",
            {
                "title": "Auto QA Lifecycle",
                "prompt": "Clean acoustic folk guitar",
                "creation_mode": "instrumental",
                "duration": 4,
                "bpm": 104,
                "keyscale": "C major",
                "take_count": 1,
            },
        )
        st = self._wait_idle()
        parent_id = st["tracks"][0]["id"]

        self.worker.handle("track.retake", {"track_id": parent_id, "at_seconds": 1.5, "take_count": 1})
        st = self._wait_idle()
        retake_trk = st["tracks"][0]
        self.assertEqual(retake_trk["take_variant"], "retake")
        self.assertIsInstance(retake_trk.get("qa"), dict)

        self.worker.handle(
            "track.replaceSection",
            {"track_id": parent_id, "start_seconds": 1.0, "end_seconds": 2.0, "take_count": 1},
        )
        st = self._wait_idle()
        rep_trk = st["tracks"][0]
        self.assertEqual(rep_trk["take_variant"], "replace")
        self.assertIsInstance(rep_trk.get("qa"), dict)

        self.worker.handle("track.rerender", {"track_id": parent_id, "strength": 0.4, "take_count": 1})
        st = self._wait_idle()
        rr_trk = st["tracks"][0]
        self.assertEqual(rr_trk["take_variant"], "rerender")
        self.assertIsInstance(rr_trk.get("qa"), dict)

        self.worker.handle("stems.separate", {"track_id": parent_id, "model": "htdemucs"})
        mix_res = self.worker.handle(
            "stems.saveMix",
            {
                "track_id": parent_id,
                "tracks": [{"name": "drums", "volume": 1.0}, {"name": "bass", "volume": 0.8}],
            },
        )
        self.assertIsInstance(mix_res["track"].get("qa"), dict)


class TestCLIMusicianFormTransferAndLoopMode(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="td-v72-cli-")
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_parser_accepts_v72_musician_gen_flags(self) -> None:
        parser = build_parser()
        args = parser.parse_args(
            [
                "musician",
                "gen",
                "--preset",
                "01-8bit-virtuoso",
                "--form-transfer",
                "--draft-lyrics-file",
                "draft.txt",
                "--keep-vocal-ref",
                "--loop-mode",
                "--json",
            ]
        )
        self.assertTrue(args.form_transfer)
        self.assertEqual(args.draft_lyrics_file, "draft.txt")
        self.assertTrue(args.keep_vocal_ref)
        self.assertTrue(args.loop_mode)

    def test_musician_gen_form_transfer_and_loop_mode_flow(self) -> None:
        parser = build_parser()
        out_wav = self.root / "out_transfer.wav"
        args = parser.parse_args(
            [
                "musician",
                "gen",
                "--preset",
                "01-8bit-virtuoso",
                "--form-transfer",
                "--loop-mode",
                "-d",
                "4",
                "-o",
                str(out_wav),
                "--no-autostart",
                "--json",
            ]
        )
        mgr = AceMusicManager(paths=ProjectPaths.discover(root=self.root))

        def _fake_generate(caption: str, output_path: Path, **kwargs: Any) -> GenerationResult:
            _write_stereo_test_wav(Path(output_path), duration=4.0)
            return GenerationResult(
                session_id="cli-gen-001",
                output_path=Path(output_path),
                audio_format="wav",
                elapsed_seconds=1.2,
                duration_seconds=4.0,
                seed=kwargs.get("seed") or 7,
                caption=caption,
                plan={
                    "bpm": kwargs.get("bpm") or 148,
                    "keyscale": kwargs.get("keyscale") or "C major",
                    "timesignature": kwargs.get("timesignature") or 4,
                    "duration": 4.0,
                    "language": "zxx",
                    "caption": caption,
                },
                score_abc=kwargs.get("score"),
            )

        stdout_buf = io.StringIO()
        stderr_buf = io.StringIO()
        with mock.patch.object(
            mgr,
            "compose_score_only",
            return_value={
                "session_id": "cli-score-001",
                "plan": {"bpm": 148, "keyscale": "C major"},
                "score_abc": SAMPLE_SIX_SECTION_ABC,
                "elapsed_seconds": 0.4,
            },
        ) as m_score, mock.patch.object(mgr, "generate", side_effect=_fake_generate) as m_gen:
            with redirect_stdout(stdout_buf), redirect_stderr(stderr_buf):
                rc = _cmd_musician(mgr, args)

        self.assertEqual(rc, 0)
        m_score.assert_called_once()
        m_gen.assert_called_once()
        gen_kwargs = m_gen.call_args.kwargs
        self.assertTrue(gen_kwargs["abc"])
        self.assertEqual(gen_kwargs["lyrics"], "")
        self.assertIsNotNone(gen_kwargs["score"])
        self.assertFalse(has_vocal_melody(gen_kwargs["score"]))
        self.assertIn("seamless loop", gen_kwargs["caption"].lower())
        self.assertIn("purely instrumental, no vocals", gen_kwargs["caption"].lower())
        self.assertEqual(gen_kwargs["sampling"]["music"]["penalty"], 1.18)

        payload = json.loads(stdout_buf.getvalue())
        res = payload["result"]
        self.assertEqual(res["form_method"], "vocal-score-transfer")
        self.assertTrue(res["loop_mode"])
        self.assertGreater(res["transfer_stats"]["moved"], 0)
        self.assertFalse(res["transfer_stats"]["post_has_vocal"])
        self.assertIsInstance(res.get("qa"), dict)
        self.assertEqual(res["qa"]["kind"], "music")

    def test_missing_draft_lyrics_file_returns_clean_cli_error(self) -> None:
        missing = self.root / "does_not_exist.txt"
        stderr_buf = io.StringIO()
        with mock.patch.dict("os.environ", {"TAPE_DECK_HOME": str(self.root)}):
            with redirect_stderr(stderr_buf):
                rc = cli_main(
                    [
                        "musician",
                        "gen",
                        "--preset",
                        "01-8bit-virtuoso",
                        "--form-transfer",
                        "--draft-lyrics-file",
                        str(missing),
                        "--no-autostart",
                    ]
                )
        self.assertEqual(rc, 1)
        self.assertIn("draft lyrics file not found", stderr_buf.getvalue().lower())

    def test_invalid_utf8_draft_lyrics_file_returns_clean_cli_error(self) -> None:
        bad_file = self.root / "bad_utf8.txt"
        bad_file.write_bytes(b"\xff\xfe\x80\x81invalid")
        stderr_buf = io.StringIO()
        with mock.patch.dict("os.environ", {"TAPE_DECK_HOME": str(self.root)}):
            with redirect_stderr(stderr_buf):
                rc = cli_main(
                    [
                        "musician",
                        "gen",
                        "--preset",
                        "01-8bit-virtuoso",
                        "--form-transfer",
                        "--draft-lyrics-file",
                        str(bad_file),
                        "--no-autostart",
                    ]
                )
        self.assertEqual(rc, 1)
        self.assertIn("failed to read draft lyrics file", stderr_buf.getvalue().lower())

    def test_form_transfer_conflict_with_skeleton_or_score_file_errors(self) -> None:
        stderr_buf = io.StringIO()
        with mock.patch.dict("os.environ", {"TAPE_DECK_HOME": str(self.root)}):
            with redirect_stderr(stderr_buf):
                rc = cli_main(
                    [
                        "musician",
                        "gen",
                        "--preset",
                        "01-8bit-virtuoso",
                        "--form-transfer",
                        "--skeleton",
                        "--no-autostart",
                    ]
                )
        self.assertEqual(rc, 1)
        self.assertIn("cannot be combined", stderr_buf.getvalue().lower())

    def test_cli_loop_mode_preserves_explicit_penalty_and_zh_budget(self) -> None:
        parser = build_parser()
        out_wav = self.root / "out_loop_pen.wav"
        args = parser.parse_args(
            [
                "musician",
                "gen",
                "--preset",
                "01-8bit-virtuoso",
                "--loop-mode",
                "--penalty",
                "1.3",
                "--lang",
                "zh-CN",
                "-d",
                "4",
                "-o",
                str(out_wav),
                "--no-autostart",
                "--json",
            ]
        )
        mgr = AceMusicManager(paths=ProjectPaths.discover(root=self.root))

        def _fake_generate(caption: str, output_path: Path, **kwargs: Any) -> GenerationResult:
            _write_stereo_test_wav(Path(output_path), duration=4.0)
            return GenerationResult(
                session_id="cli-loop-001",
                output_path=Path(output_path),
                audio_format="wav",
                elapsed_seconds=0.5,
                duration_seconds=4.0,
                seed=11,
                caption=caption,
                plan={"bpm": 132, "keyscale": "C major", "timesignature": 4, "duration": 4.0, "language": "zxx", "caption": caption},
                score_abc=None,
            )

        stdout_buf = io.StringIO()
        stderr_buf = io.StringIO()
        with mock.patch.object(mgr, "generate", side_effect=_fake_generate) as m_gen:
            with redirect_stdout(stdout_buf), redirect_stderr(stderr_buf):
                rc = _cmd_musician(mgr, args)

        self.assertEqual(rc, 0)
        gen_kwargs = m_gen.call_args.kwargs
        self.assertEqual(gen_kwargs["sampling"]["music"]["penalty"], 1.3)
        self.assertIn("无缝", gen_kwargs["caption"])
        self.assertLessEqual(len(gen_kwargs["caption"]) + len(gen_kwargs["lyrics"]), 4060)


class TestV72ReviewRegressionGuards(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="td-v72-reg-")
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_en_and_zh_vocal_instrumental_prompt_stripping(self) -> None:
        # Multi-adjective EN phrases + instrument protection (alto saxophone / tenor sax preserved!)
        p1 = (
            "Lush city-pop funk with soaring female lead vocals, expressive vocal melody, "
            "male vocalist, soprano, falsetto, baritone chant, choir singing, smooth alto saxophone, "
            "and tenor sax"
        )
        ins1 = build_instrumental_render_prompt(p1)
        low1 = ins1.lower()
        for banned in ("vocals", "vocalist", "soprano", "falsetto", "chant", "choir", "singing", "vocal melody"):
            if banned == "vocals":
                self.assertNotIn("lead vocals", low1)
            else:
                self.assertNotIn(banned, low1)
        self.assertIn("alto saxophone", low1)
        self.assertIn("tenor sax", low1)
        self.assertTrue(low1.endswith("purely instrumental, no vocals"))
        self.assertNotIn(",,", ins1)
        self.assertNotIn(", ,", ins1)

        # Chinese vocal/instrumental stripping
        p_zh = "国风武侠史诗，带有深情女声主唱、男声独唱、人声合唱与唱词，配古筝和竹笛，纯器乐，无人声，无声乐"
        ins_zh = build_instrumental_render_prompt(p_zh)
        for zh_banned in ("女声", "男声", "主唱", "独唱", "合唱", "唱词", "人声", "纯器乐", "无人声", "无声乐"):
            self.assertNotIn(zh_banned, ins_zh)
        self.assertIn("古筝", ins_zh)
        self.assertIn("竹笛", ins_zh)
        self.assertNotIn("，，", ins_zh)
        self.assertNotIn("、、", ins_zh)

        # Vocal draft prompt strips EN & ZH instrumental-only tags cleanly
        vd = build_vocal_draft_prompt("国风古筝配乐；纯音乐（无人声）；纯器乐；无声乐", "zh")
        for zh_inst in ("纯音乐", "无人声", "纯器乐", "无声乐"):
            self.assertNotIn(zh_inst, vd)
        self.assertIn("Mandarin Chinese lead vocal melody", vd)
        self.assertNotIn("；；", vd)

    def test_worker_loop_mode_preserves_explicit_penalty(self) -> None:
        worker = StudioWorker(home_dir=self.root, fixture_mode=False)
        captured: list[dict[str, Any]] = []
        try:
            def _fake_generate(caption: str, output_path: Path, **kwargs: Any) -> GenerationResult:
                captured.append(kwargs.get("sampling") or {})
                _write_stereo_test_wav(Path(output_path), duration=2.0)
                return GenerationResult(
                    session_id="pen-test",
                    output_path=Path(output_path),
                    audio_format="wav",
                    elapsed_seconds=0.1,
                    duration_seconds=2.0,
                    seed=1,
                    caption=caption,
                    plan={"bpm": 120, "keyscale": "C major", "duration": 2.0, "language": "zxx", "caption": caption},
                )

            with mock.patch.object(worker.manager, "generate", side_effect=_fake_generate):
                for pen in (1.3, 1.0, 1.2, 1.25, None):
                    sampling = {"music": {"penalty": pen}} if pen is not None else None
                    worker.handle(
                        "track.generate",
                        {
                            "title": f"Pen {pen}",
                            "prompt": "8-bit game loop",
                            "creation_mode": "instrumental",
                            "loop_mode": True,
                            "sampling": sampling,
                            "duration": 2,
                            "take_count": 1,
                        },
                    )
                    deadline = time.monotonic() + 10.0
                    while time.monotonic() < deadline and worker.state()["busy"]:
                        time.sleep(0.03)
            self.assertEqual([c["music"]["penalty"] for c in captured], [1.3, 1.0, 1.2, 1.18, 1.18])
        finally:
            worker.shutdown()

    def test_worker_keep_vocal_ref_multitake_order_and_kept_on_step3_failure(self) -> None:
        worker = StudioWorker(home_dir=self.root, fixture_mode=True)
        try:
            # 1. Multi-take (take_count=2) deterministic ordering: [ins_A, ins_B, vocal_A, vocal_B]
            worker.handle(
                "track.generate",
                {
                    "title": "Batch Ref Order",
                    "prompt": "Guofeng wuxia battle",
                    "creation_mode": "instrumental",
                    "instrumental_strategy": "vocal-score-transfer",
                    "draft_lyrics": SAMPLE_DRAFT_LYRICS,
                    "keep_vocal_reference": True,
                    "duration": 4,
                    "bpm": 120,
                    "keyscale": "C major",
                    "take_count": 2,
                },
            )
            deadline = time.monotonic() + 15.0
            while time.monotonic() < deadline and worker.state()["busy"]:
                time.sleep(0.05)
            st = worker.state()
            self.assertEqual(len(st["tracks"]), 4)
            job_results = st["jobs"][0]["results"]
            self.assertEqual([t["id"] for t in st["tracks"]], [t["id"] for t in job_results])
            self.assertEqual(
                [t.get("form_method") for t in st["tracks"]],
                ["vocal-score-transfer", "vocal-score-transfer", None, None],
            )
            self.assertEqual(
                [t.get("take_variant") for t in st["tracks"][2:]],
                ["vocal-ref", "vocal-ref"],
            )
        finally:
            worker.shutdown()

        # 2. Failure in Step 3 keeps the finished vocal reference
        root2 = self.root / "orphan_check"
        root2.mkdir(parents=True, exist_ok=True)
        worker2 = StudioWorker(home_dir=root2, fixture_mode=False)
        try:
            call_n = {"n": 0}

            def _step1_ok_step3_fail(caption: str, output_path: Path, **kwargs: Any) -> GenerationResult:
                call_n["n"] += 1
                if call_n["n"] == 1:
                    _write_stereo_test_wav(Path(output_path), duration=2.0)
                    return GenerationResult(
                        session_id="vref-1",
                        output_path=Path(output_path),
                        audio_format="wav",
                        elapsed_seconds=0.1,
                        duration_seconds=2.0,
                        seed=1,
                        caption=caption,
                        plan={"bpm": 116, "keyscale": "C major", "duration": 2.0},
                        score_abc=SAMPLE_SIX_SECTION_ABC,
                    )
                raise AceMusicError("Simulated Step 3 GPU failure")

            with mock.patch.object(worker2.manager, "generate", side_effect=_step1_ok_step3_fail):
                worker2.handle(
                    "track.generate",
                    {
                        "title": "Kept Reference",
                        "prompt": "City pop",
                        "creation_mode": "instrumental",
                        "instrumental_strategy": "vocal-score-transfer",
                        "draft_lyrics": SAMPLE_DRAFT_LYRICS,
                        "keep_vocal_reference": True,
                        "duration": 4,
                        "take_count": 1,
                    },
                )
                deadline = time.monotonic() + 10.0
                while time.monotonic() < deadline and worker2.state()["busy"]:
                    time.sleep(0.03)
            st2 = worker2.state()
            self.assertEqual(st2["jobs"][0]["status"], "failed")
            self.assertEqual([t["take_variant"] for t in st2["tracks"]], ["vocal-ref"])
            self.assertTrue(Path(st2["tracks"][0]["audio_path"]).is_file())
            self.assertEqual([t["id"] for t in st2["jobs"][0]["results"]], [st2["tracks"][0]["id"]])
        finally:
            worker2.shutdown()

    def test_track_evaluate_qa_concurrent_delete_skips_save(self) -> None:
        worker = StudioWorker(home_dir=self.root, fixture_mode=True)
        try:
            worker.handle(
                "track.generate",
                {"title": "To Delete", "prompt": "Folk guitar", "creation_mode": "instrumental", "duration": 4, "take_count": 1},
            )
            deadline = time.monotonic() + 10.0
            while time.monotonic() < deadline and worker.state()["busy"]:
                time.sleep(0.05)
            tid = worker.state()["tracks"][0]["id"]

            orig_compute = worker._compute_track_qa

            def _compute_and_delete(tr: dict[str, Any], rec: Any) -> Any:
                res = orig_compute(tr, rec)
                with worker._lock:
                    worker.tracks[:] = [t for t in worker.tracks if t.get("id") != tid]
                return res

            with mock.patch.object(worker, "_compute_track_qa", side_effect=_compute_and_delete), mock.patch.object(
                worker, "_save_tracks"
            ) as m_save:
                with self.assertRaises(AceMusicError) as ctx:
                    worker.handle("track.evaluateQa", {"id": tid})
                self.assertIn("track not found", str(ctx.exception).lower())
                m_save.assert_not_called()
        finally:
            worker.shutdown()

    def test_compile_musician_recipe_loop_mode_and_catalog_instruments_guard(self) -> None:
        from tape_deck.catalog import validate_entry

        loop_rec = dict(PRESET_BY_ID["01-8bit-virtuoso"])
        loop_rec["loop_mode"] = True
        compiled_en = compile_musician_recipe(loop_rec, prompt_lang="en")
        compiled_zh = compile_musician_recipe(loop_rec, prompt_lang="zh-CN")
        self.assertIn("seamless loop", compiled_en["prompt_en"].lower())
        self.assertIn("fade-out", compiled_en["prompt_en"].lower())
        self.assertIn("无缝", compiled_zh["prompt_zh"])
        self.assertEqual(compiled_en["engine_options"]["sampling"]["music"]["penalty"], 1.18)
        self.assertLessEqual(len(compiled_en["active_prompt"]) + len(compiled_en["compiled_lyrics"]), 4060)

        entry = validate_entry(
            {
                "id": "guard-1",
                "genre": {"en": "Game", "zh-CN": "游戏"},
                "title": {"en": "Guard Test", "zh-CN": "测试"},
                "summary": {"en": "", "zh-CN": ""},
                "prompt": "Test prompt",
                "stage_markers": [{"tag": "Intro", "instruments": "not-a-list", "note": "ok"}],
            }
        )
        self.assertEqual(entry["stage_markers"][0]["instruments"], [])


if __name__ == "__main__":
    unittest.main()
