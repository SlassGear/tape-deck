"""Unit tests for session retake, reference audio upload, SheetSage2 cover transcription, and new CLI commands."""

from __future__ import annotations

import gc
import http.server
import io
import json
import os
import stat
import sys
import tempfile
import threading
import time
import types
import unittest
import urllib.parse
import warnings
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tape_deck.cli import build_parser, main as cli_main
from tape_deck.client import AceMusicError, AceMusicManager, ProjectPaths
from tape_deck.worker import StudioWorker, _generate_fixture_wav


FAKE_MP3_BYTES = b"ID3\x03\x00\x00\x00\x00\x00\x21fake-mp3-audio-payload" * 4
FAKE_WAV_BYTES = b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00\x44\xac\x00\x00\x88\x58\x01\x00\x02\x00\x10\x00data\x00\x00\x00\x00"
SAMPLE_ABC = "X:1\nT:Test\nM:4/4\nK:C\nCDEF|"


class _MockAceState:
    def __init__(self) -> None:
        self.retake_requests: list[dict[str, Any]] = []
        self.upload_requests: list[dict[str, Any]] = []
        self.score_requests: list[str] = []
        self.generate_requests: list[dict[str, Any]] = []
        self.force_retake_status: int | None = None
        self.force_upload_status: int | None = None
        self.force_score_status: int | None = None
        self.force_score_body: dict[str, Any] | None = None
        self.events_enoent_once: bool = False
        self._events_calls: int = 0


def _make_mock_handler(state: _MockAceState):
    class MockAceHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, code: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _send_bytes(self, code: int, payload: bytes, content_type: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path == "/api/health":
                self._send_json(200, {"ok": True})
                return
            if path == "/api/identity":
                self._send_json(200, {"name": "acemusic", "version": "mock-1.0"})
                return
            if path == "/api/info":
                self._send_json(
                    200,
                    {"readiness": "ready", "busy": False, "queued": [], "running": []},
                )
                return
            if path == "/api/launch":
                self._send_json(200, {"pid": 99999})
                return

            if path in (
                "/api/sessions/retake_sess_001/events",
                "/api/sessions/cover_sess_001/events",
            ):
                state._events_calls += 1
                if state.events_enoent_once and state._events_calls == 1:
                    self._send_json(500, {"error": "No such file or directory (os error 2)"})
                    return
                self._send_json(
                    200,
                    {
                        "status": "complete",
                        "events": [
                            {"seq": 1, "event": "status", "seed": 424242},
                            {
                                "seq": 2,
                                "event": "metadata",
                                "metadata": {
                                    "bpm": 120,
                                    "keyscale": "C major",
                                    "timesignature": 4,
                                    "duration": 15,
                                    "caption": "Mock generated track",
                                },
                            },
                            {"seq": 3, "event": "abc_final", "text": SAMPLE_ABC},
                            {
                                "seq": 4,
                                "event": "audio",
                                "end": 48000 * 15,
                                "sample_rate": 48000,
                            },
                        ],
                    },
                )
                return

            if path in (
                "/api/sessions/retake_sess_001/mp3",
                "/api/sessions/cover_sess_001/mp3",
            ):
                self._send_bytes(200, FAKE_MP3_BYTES, "audio/mpeg")
                return

            if path in (
                "/api/sessions/retake_sess_001/wav",
                "/api/sessions/cover_sess_001/wav",
            ):
                self._send_bytes(200, FAKE_WAV_BYTES, "audio/wav")
                return

            self._send_json(404, {"error": f"Not found: {path}"})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length > 0 else b""

            if path.startswith("/api/sessions/") and path.endswith("/retake"):
                if state.force_retake_status is not None:
                    self._send_json(
                        state.force_retake_status,
                        {"error": f"forced retake error {state.force_retake_status}"},
                    )
                    return
                session_id = urllib.parse.unquote(
                    path[len("/api/sessions/") : -len("/retake")]
                )
                payload = json.loads(body.decode("utf-8")) if body else {}
                state.retake_requests.append(
                    {
                        "session_id": session_id,
                        "seconds": payload.get("seconds"),
                        "seed": payload.get("seed"),
                    }
                )
                self._send_json(200, {"session_id": "retake_sess_001"})
                return

            if path == "/api/library/upload":
                if state.force_upload_status is not None:
                    self._send_json(
                        state.force_upload_status,
                        {"error": f"forced upload error {state.force_upload_status}"},
                    )
                    return
                x_filename = self.headers.get("X-Filename")
                content_type = self.headers.get("Content-Type")
                state.upload_requests.append(
                    {
                        "x_filename": x_filename,
                        "content_type": content_type,
                        "body": body,
                    }
                )
                self._send_json(
                    200,
                    {"id": "up_sess_001", "samples": 44100, "title": "ref.wav"},
                )
                return

            if path == "/api/sessions/up_sess_001/score":
                state.score_requests.append(path)
                if state.force_score_status is not None:
                    self._send_json(
                        state.force_score_status,
                        state.force_score_body
                        or {"error": f"forced score error {state.force_score_status}"},
                    )
                    return
                if state.force_score_body is not None:
                    self._send_json(200, state.force_score_body)
                    return
                self._send_json(
                    200,
                    {
                        "abc": SAMPLE_ABC,
                        "source": "sheetsage2",
                        "seconds": 4.2,
                    },
                )
                return

            if path == "/api/sessions":
                payload = json.loads(body.decode("utf-8")) if body else {}
                state.generate_requests.append(payload)
                self._send_json(
                    200,
                    {
                        "id": "cover_sess_001",
                        "status": "running",
                        "options": {"seed": payload.get("seed", 777)},
                    },
                )
                return

            self._send_json(404, {"error": f"Not found: {path}"})

    return MockAceHandler


class RetakeUploadCoverClientTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ace-retake-cover-")
        self.tmp_dir = Path(self._tmp.name)
        self.state = _MockAceState()
        handler_cls = _make_mock_handler(self.state)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            kwargs={"poll_interval": 0.05},
            daemon=True,
        )
        self.thread.start()
        self.paths = ProjectPaths.discover(root=self.tmp_dir / "studio")
        self.mgr = AceMusicManager(
            paths=self.paths,
            host=f"http://127.0.0.1:{self.port}",
            port=self.port,
        )

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5.0)
        self._tmp.cleanup()
        gc.collect()

    def test_retake_session_mp3_and_metadata(self) -> None:
        out_path = self.tmp_dir / "out" / "retake_track.mp3"
        progress_msgs: list[str] = []

        res = self.mgr.retake_session(
            "orig_sess_123",
            12.5,
            out_path,
            seed=98765,
            audio_format="mp3",
            progress_callback=progress_msgs.append,
            extra_meta={"ui_note": "chorus variation"},
        )

        self.assertEqual(res.session_id, "retake_sess_001")
        self.assertEqual(res.output_path, out_path.resolve())
        self.assertEqual(res.output_path.read_bytes(), FAKE_MP3_BYTES)
        self.assertEqual(res.audio_format, "mp3")
        self.assertEqual(res.seed, 98765)
        self.assertEqual(res.duration_seconds, 15.0)
        self.assertEqual(res.score_abc, SAMPLE_ABC)
        self.assertIsNotNone(res.score_path)
        self.assertIsNotNone(res.metadata_path)
        assert res.metadata_path is not None

        meta = json.loads(res.metadata_path.read_text(encoding="utf-8"))
        self.assertEqual(meta["parent_session_id"], "orig_sess_123")
        self.assertEqual(meta["retake_at_seconds"], 12.5)
        self.assertEqual(meta["seed"], 98765)
        self.assertEqual(meta["session_id"], "retake_sess_001")
        self.assertEqual(meta["ui_note"], "chorus variation")

        self.assertEqual(len(self.state.retake_requests), 1)
        self.assertEqual(
            self.state.retake_requests[0],
            {"session_id": "orig_sess_123", "seconds": 12.5, "seed": 98765},
        )
        self.assertTrue(any("retake session" in m for m in progress_msgs))

    def test_retake_session_wav_random_seed_and_enoent_retry(self) -> None:
        self.state.events_enoent_once = True
        out_path = self.tmp_dir / "retake_wav.wav"

        res = self.mgr.retake_session(
            "orig_sess_456",
            0.0,
            out_path,
            audio_format="wav",
        )

        self.assertEqual(res.output_path.read_bytes(), FAKE_WAV_BYTES)
        self.assertIsInstance(res.seed, int)
        self.assertGreater(res.seed or 0, 0)
        self.assertEqual(len(self.state.retake_requests), 1)
        self.assertEqual(self.state.retake_requests[0]["seconds"], 0.0)
        self.assertEqual(self.state.retake_requests[0]["seed"], res.seed)

    def test_retake_session_validation(self) -> None:
        out_path = self.tmp_dir / "bad.mp3"
        with self.assertRaises(AceMusicError):
            self.mgr.retake_session("   ", 5.0, out_path)
        with self.assertRaises(AceMusicError):
            self.mgr.retake_session("sess_1", -0.5, out_path)
        with self.assertRaises(AceMusicError):
            self.mgr.retake_session("sess_1", float("nan"), out_path)

    def test_retake_session_rejects_bad_audio_format_before_http(self) -> None:
        out_path = self.tmp_dir / "bad.aac"
        with mock.patch.object(self.mgr, "ensure_ready") as ensure_mock:
            with self.assertRaises(AceMusicError) as ctx:
                self.mgr.retake_session("orig_1", 5.0, out_path, audio_format="aac")
        self.assertIn("Unsupported audio format", str(ctx.exception))
        ensure_mock.assert_not_called()
        self.assertEqual(len(self.state.retake_requests), 0)

    def test_upload_audio_ascii_and_chinese_filename(self) -> None:
        ascii_file = self.tmp_dir / "ref.wav"
        ascii_file.write_bytes(FAKE_WAV_BYTES)
        resp_ascii = self.mgr.upload_audio(ascii_file)
        self.assertEqual(resp_ascii["session_id"], "up_sess_001")
        self.assertEqual(resp_ascii["id"], "up_sess_001")
        self.assertEqual(resp_ascii["samples"], 44100)
        self.assertEqual(self.state.upload_requests[-1]["x_filename"], "ref.wav")
        self.assertEqual(
            self.state.upload_requests[-1]["content_type"], "application/octet-stream"
        )
        self.assertEqual(self.state.upload_requests[-1]["body"], FAKE_WAV_BYTES)

        zh_file = self.tmp_dir / "夜色钢琴测试.wav"
        zh_file.write_bytes(FAKE_WAV_BYTES + b"\x01\x02\x03")
        resp_zh = self.mgr.upload_audio(zh_file)
        self.assertEqual(resp_zh["session_id"], "up_sess_001")
        sent_header = self.state.upload_requests[-1]["x_filename"]
        self.assertIsInstance(sent_header, str)
        sent_header.encode("ascii")  # must be pure ASCII
        self.assertTrue(sent_header.endswith(".wav"))
        self.assertEqual(urllib.parse.unquote(sent_header), "夜色钢琴测试.wav")
        self.assertEqual(
            self.state.upload_requests[-1]["body"], FAKE_WAV_BYTES + b"\x01\x02\x03"
        )

    def test_upload_audio_missing_file_raises(self) -> None:
        with self.assertRaises(AceMusicError):
            self.mgr.upload_audio(self.tmp_dir / "does_not_exist.wav")

    def test_upload_audio_rejects_unsupported_extension(self) -> None:
        bad_file = self.tmp_dir / "notes.txt"
        bad_file.write_text("not audio", encoding="utf-8")
        with mock.patch.object(self.mgr, "ensure_ready") as ensure_mock:
            with self.assertRaises(AceMusicError) as ctx:
                self.mgr.upload_audio(bad_file)
        self.assertIn("Unsupported audio file extension", str(ctx.exception))
        ensure_mock.assert_not_called()
        self.assertEqual(len(self.state.upload_requests), 0)

    def test_transcribe_audio_to_abc_raises_on_empty_abc(self) -> None:
        ref = self.tmp_dir / "empty_abc.wav"
        ref.write_bytes(FAKE_WAV_BYTES)
        self.state.force_score_body = {"abc": "   ", "source": "sheetsage2", "seconds": 0.1}
        with self.assertRaises(AceMusicError) as ctx:
            self.mgr.transcribe_audio_to_abc(ref)
        self.assertIn("acemusic sheetsage2 <folder>", str(ctx.exception))
        self.state.force_score_body = None

    def test_transcribe_audio_to_abc_success(self) -> None:
        ref = self.tmp_dir / "melody_ref.wav"
        ref.write_bytes(FAKE_WAV_BYTES)
        res = self.mgr.transcribe_audio_to_abc(ref)
        self.assertEqual(
            res,
            {
                "session_id": "up_sess_001",
                "abc": SAMPLE_ABC,
                "seconds": 4.2,
                "source": "sheetsage2",
                "filename": "melody_ref.wav",
            },
        )
        self.assertEqual(self.state.score_requests, ["/api/sessions/up_sess_001/score"])

    def test_transcribe_audio_sheetsage2_unavailable_error_message(self) -> None:
        ref = self.tmp_dir / "melody_ref.wav"
        ref.write_bytes(FAKE_WAV_BYTES)
        self.state.force_score_status = 503
        self.state.force_score_body = {"error": "SheetSage2 is not configured on this server"}

        with self.assertRaises(AceMusicError) as ctx:
            self.mgr.transcribe_audio_to_abc(ref)
        self.assertIn("acemusic sheetsage2 <folder>", str(ctx.exception))
        gc.collect()

    def test_http_errors_400_500_close_cleanly_without_resource_warning(self) -> None:
        ref = self.tmp_dir / "err_ref.wav"
        ref.write_bytes(FAKE_WAV_BYTES)

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", ResourceWarning)

            self.state.force_retake_status = 400
            with self.assertRaises(AceMusicError) as ctx1:
                self.mgr.retake_session("orig_1", 4.0, self.tmp_dir / "err1.mp3", seed=1)
            self.assertIn("HTTP 400", str(ctx1.exception))

            self.state.force_retake_status = 500
            with self.assertRaises(AceMusicError) as ctx2:
                self.mgr.retake_session("orig_1", 4.0, self.tmp_dir / "err2.mp3", seed=1)
            self.assertIn("HTTP 500", str(ctx2.exception))
            self.state.force_retake_status = None

            self.state.force_upload_status = 400
            with self.assertRaises(AceMusicError) as ctx3:
                self.mgr.upload_audio(ref)
            self.assertIn("HTTP 400", str(ctx3.exception))

            self.state.force_upload_status = 500
            with self.assertRaises(AceMusicError) as ctx4:
                self.mgr.upload_audio(ref)
            self.assertIn("HTTP 500", str(ctx4.exception))
            self.state.force_upload_status = None

            self.state.force_score_status = 500
            self.state.force_score_body = {"error": "internal decoder crash"}
            with self.assertRaises(AceMusicError) as ctx5:
                self.mgr.transcribe_audio_to_abc(ref)
            self.assertIn("HTTP 500", str(ctx5.exception))
            self.state.force_score_status = None
            self.state.force_score_body = None

            gc.collect()
            resource_warnings = [w for w in caught if issubclass(w.category, ResourceWarning)]
            self.assertEqual(len(resource_warnings), 0, [str(w.message) for w in resource_warnings])

    def test_sheetsage2_status_missing_binary_and_parsed_json(self) -> None:
        with mock.patch.object(self.mgr, "detect_binary", return_value=None):
            st = self.mgr.sheetsage2_status("/opt/sheetsage2")
        self.assertFalse(st["available"])
        self.assertEqual(st["configured_dir"], "/opt/sheetsage2")
        self.assertEqual(st["raw"], {})
        self.assertTrue(st["message"])

        fake_proc = mock.Mock(
            returncode=0,
            stdout=json.dumps(
                {
                    "available": True,
                    "dir": "/data/sheetsage2",
                    "message": "SheetSage2 ready",
                }
            ),
            stderr="",
        )
        with (
            mock.patch.object(self.mgr, "detect_binary", return_value=Path("/usr/bin/acemusic")),
            mock.patch.object(self.mgr, "run_native", return_value=fake_proc) as run_mock,
        ):
            st2 = self.mgr.sheetsage2_status("/data/sheetsage2")
        run_mock.assert_called_once_with(
            ["sheetsage2", "/data/sheetsage2", "--json"],
            capture=True,
            check=False,
            timeout=15.0,
        )
        self.assertTrue(st2["available"])
        self.assertEqual(st2["configured_dir"], "/data/sheetsage2")
        self.assertEqual(st2["message"], "SheetSage2 ready")
        self.assertEqual(st2["raw"]["dir"], "/data/sheetsage2")

    def test_sheetsage2_status_rejects_flag_folder(self) -> None:
        with mock.patch.object(self.mgr, "run_native") as run_mock:
            st = self.mgr.sheetsage2_status("--help")
        self.assertFalse(st["available"])
        self.assertIn("-", st["message"])
        run_mock.assert_not_called()

    def test_cli_retake_and_cover_end_to_end(self) -> None:
        out_retake = self.tmp_dir / "cli_retake.mp3"
        stdout_buf = io.StringIO()
        stderr_buf = io.StringIO()
        env_patch = mock.patch.dict(os.environ, {"TAPE_DECK_HOME": str(self.paths.root)})
        with env_patch, redirect_stdout(stdout_buf), redirect_stderr(stderr_buf):
            rc = cli_main(
                [
                    "--host",
                    f"http://127.0.0.1:{self.port}",
                    "retake",
                    "parent_cli_01",
                    "--at",
                    "8.5",
                    "--seed",
                    "1234",
                    "-f",
                    "mp3",
                    "-o",
                    str(out_retake),
                    "--json",
                ]
            )
        self.assertEqual(rc, 0)
        parsed = json.loads(stdout_buf.getvalue())
        self.assertEqual(parsed["session_id"], "retake_sess_001")
        self.assertEqual(out_retake.read_bytes(), FAKE_MP3_BYTES)

        ref = self.tmp_dir / "cover_input.wav"
        ref.write_bytes(FAKE_WAV_BYTES)
        out_cover = self.tmp_dir / "cli_cover.wav"
        stdout_buf2 = io.StringIO()
        stderr_buf2 = io.StringIO()
        with env_patch, redirect_stdout(stdout_buf2), redirect_stderr(stderr_buf2):
            rc2 = cli_main(
                [
                    "--host",
                    f"http://127.0.0.1:{self.port}",
                    "cover",
                    str(ref),
                    "Lush symphonic orchestral arrangement",
                    "--transpose",
                    "2",
                    "--octave",
                    "-1",
                    "-d",
                    "30",
                    "--seed",
                    "555",
                    "-f",
                    "wav",
                    "-o",
                    str(out_cover),
                    "--json",
                ]
            )
        self.assertEqual(rc2, 0)
        parsed2 = json.loads(stdout_buf2.getvalue())
        self.assertEqual(parsed2["transcription"]["abc"], SAMPLE_ABC)
        self.assertEqual(parsed2["result"]["session_id"], "cover_sess_001")
        self.assertEqual(out_cover.read_bytes(), FAKE_WAV_BYTES)
        self.assertEqual(len(self.state.generate_requests), 1)
        gen_req = self.state.generate_requests[0]
        self.assertEqual(gen_req["score"], SAMPLE_ABC)
        self.assertEqual(gen_req["score_semitones"], 2)
        self.assertEqual(gen_req["score_octaves"], -1)
        self.assertEqual(gen_req["duration"], 30.0)

        # Cover with unavailable SheetSage2 should exit cleanly with helpful instructions
        self.state.force_score_status = 503
        self.state.force_score_body = {"error": "SheetSage2 not installed"}
        stdout_buf3 = io.StringIO()
        stderr_buf3 = io.StringIO()
        with env_patch, redirect_stdout(stdout_buf3), redirect_stderr(stderr_buf3):
            rc3 = cli_main(
                [
                    "--host",
                    f"http://127.0.0.1:{self.port}",
                    "cover",
                    str(ref),
                    "Acoustic guitar cover",
                ]
            )
        self.assertEqual(rc3, 1)
        self.assertIn("acemusic sheetsage2 <folder>", stderr_buf3.getvalue())

    def test_cli_reverse_without_generate_does_not_start_service(self) -> None:
        ref = self.tmp_dir / "ref_style.wav"
        ref.write_bytes(FAKE_WAV_BYTES)
        fake_mod = types.ModuleType("tape_deck.style_reverse")
        fake_mod.analyze_reference_audio = lambda p: {  # type: ignore[attr-defined]
            "file": str(p),
            "bpm": 124,
            "keyscale": "A minor",
            "duration": 18.0,
            "recommended_mode": "instrumental",
            "prompt_en": "Atmospheric synthwave instrumental with analog arpeggios.",
        }
        stdout_buf = io.StringIO()
        stderr_buf = io.StringIO()
        with (
            mock.patch.dict(os.environ, {"TAPE_DECK_HOME": str(self.paths.root)}),
            mock.patch.dict(sys.modules, {"tape_deck.style_reverse": fake_mod}),
            mock.patch.object(AceMusicManager, "ensure_ready") as ensure_mock,
            mock.patch.object(AceMusicManager, "start_service") as start_mock,
            redirect_stdout(stdout_buf),
            redirect_stderr(stderr_buf),
        ):
            rc = cli_main(["reverse", str(ref), "--json"])
        self.assertEqual(rc, 0)
        ensure_mock.assert_not_called()
        start_mock.assert_not_called()
        parsed = json.loads(stdout_buf.getvalue())
        self.assertEqual(parsed["recommended_mode"], "instrumental")
        self.assertIn("synthwave", parsed["prompt_en"])

    def test_cli_reverse_missing_file_returns_clean_error_code(self) -> None:
        stdout_buf = io.StringIO()
        stderr_buf = io.StringIO()
        with (
            mock.patch.dict(os.environ, {"TAPE_DECK_HOME": str(self.paths.root)}),
            redirect_stdout(stdout_buf),
            redirect_stderr(stderr_buf),
        ):
            rc = cli_main(["reverse", str(self.tmp_dir / "nonexistent_audio.wav")])
        self.assertEqual(rc, 1)
        self.assertIn("Error:", stderr_buf.getvalue())

    def test_cli_cover_rejects_empty_prompt_before_transcribe(self) -> None:
        ref = self.tmp_dir / "cover_empty.wav"
        ref.write_bytes(FAKE_WAV_BYTES)
        stdout_buf = io.StringIO()
        stderr_buf = io.StringIO()
        with (
            mock.patch.dict(os.environ, {"TAPE_DECK_HOME": str(self.paths.root)}),
            mock.patch.object(AceMusicManager, "transcribe_audio_to_abc") as tr_mock,
            redirect_stdout(stdout_buf),
            redirect_stderr(stderr_buf),
        ):
            rc = cli_main(["cover", str(ref), "   "])
        self.assertEqual(rc, 1)
        self.assertIn("Error:", stderr_buf.getvalue())
        tr_mock.assert_not_called()


class WorkerV6SecurityAndRetakeTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ace-worker-v6-")
        self.tmp_dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()
        gc.collect()

    def test_api_key_masking_preservation_clear_and_0600_perms(self) -> None:
        worker = StudioWorker(home_dir=self.tmp_dir / "home", fixture_mode=True)
        try:
            st0 = worker.handle("state", {})
            self.assertEqual(st0["settings"]["style_reverse_api_key"], "")
            self.assertFalse(st0["settings"]["style_reverse_api_key_set"])

            # Save a real API key -> masked in state(), persisted on disk with 0o600 on POSIX
            st1 = worker.handle("setup.set", {"style_reverse_api_key": "sk-secret-value-123"})
            self.assertEqual(st1["settings"]["style_reverse_api_key"], "")
            self.assertTrue(st1["settings"]["style_reverse_api_key_set"])
            self.assertEqual(worker.settings["style_reverse_api_key"], "sk-secret-value-123")
            if os.name != "nt":
                mode = stat.S_IMODE(worker.settings_file.stat().st_mode)
                self.assertEqual(mode, 0o600)

            # Empty submission preserves existing key
            st2 = worker.handle(
                "setup.set",
                {"style_reverse_api_key": "", "style_reverse_model": "gpt-4o-audio"},
            )
            self.assertEqual(st2["settings"]["style_reverse_api_key"], "")
            self.assertTrue(st2["settings"]["style_reverse_api_key_set"])
            self.assertEqual(worker.settings["style_reverse_api_key"], "sk-secret-value-123")
            self.assertEqual(st2["settings"]["style_reverse_model"], "gpt-4o-audio")

            # Explicit clear removes saved key
            st3 = worker.handle("setup.set", {"style_reverse_api_key_clear": True})
            self.assertEqual(st3["settings"]["style_reverse_api_key"], "")
            self.assertFalse(st3["settings"]["style_reverse_api_key_set"])
            self.assertEqual(worker.settings["style_reverse_api_key"], "")
        finally:
            worker.shutdown()

    def test_track_retake_validation_nan_short_and_missing_session_id(self) -> None:
        # Fixture mode: NaN and short track (<= 2.0s)
        worker = StudioWorker(home_dir=self.tmp_dir / "home_val", fixture_mode=True)
        try:
            short_wav = worker.manager.paths.tracks_dir / "short.wav"
            _generate_fixture_wav(short_wav, duration=1.8, bpm=120)
            long_wav = worker.manager.paths.tracks_dir / "long.wav"
            _generate_fixture_wav(long_wav, duration=6.0, bpm=120)
            worker.tracks = [
                {
                    "id": "tr-short",
                    "session_id": "sess-short",
                    "title": "Short Track",
                    "audio_path": str(short_wav),
                    "duration": 1.8,
                    "duration_seconds": 1.8,
                },
                {
                    "id": "tr-long",
                    "session_id": "sess-long",
                    "title": "Long Track",
                    "audio_path": str(long_wav),
                    "duration": 30.0,
                    "duration_seconds": 0,  # fallback to duration=30.0
                },
            ]

            with self.assertRaises(ValueError):
                worker.handle("track.retake", {"track_id": "tr-long", "at_seconds": float("nan")})
            with self.assertRaises(ValueError):
                worker.handle("track.retake", {"track_id": "tr-long", "at_seconds": float("inf")})
            with self.assertRaises(ValueError) as ctx_short:
                worker.handle("track.retake", {"track_id": "tr-short", "at_seconds": 1.2})
            self.assertIn("too short", str(ctx_short.exception).lower())
        finally:
            worker.shutdown()

        # Real mode: missing/blank session_id rejected
        with mock.patch.dict(os.environ, {"TAPE_DECK_NO_AUTOSTART": "1"}):
            worker_real = StudioWorker(home_dir=self.tmp_dir / "home_real", fixture_mode=False)
            try:
                wav = worker_real.manager.paths.tracks_dir / "no_sess.wav"
                _generate_fixture_wav(wav, duration=6.0, bpm=120)
                worker_real.tracks = [
                    {
                        "id": "tr-nosess",
                        "session_id": "   ",
                        "title": "No Session Track",
                        "audio_path": str(wav),
                        "duration": 30.0,
                        "duration_seconds": 30.0,
                    }
                ]
                with self.assertRaises(AceMusicError) as ctx_sess:
                    worker_real.handle("track.retake", {"track_id": "tr-nosess", "at_seconds": 5.0})
                self.assertIn("session_id", str(ctx_sess.exception))
            finally:
                worker_real.shutdown()

    def test_chained_retake_title_deduplication(self) -> None:
        worker = StudioWorker(home_dir=self.tmp_dir / "home_chain", fixture_mode=True)
        try:
            wav = worker.manager.paths.tracks_dir / "base.wav"
            _generate_fixture_wav(wav, duration=6.0, bpm=120)
            worker.tracks = [
                {
                    "id": "tr-orig",
                    "session_id": "fixture-orig",
                    "title": "Midnight Synth · Take A",
                    "base_title": "Midnight Synth",
                    "audio_path": str(wav),
                    "duration": 30.0,
                    "duration_seconds": 30.0,
                    "bpm": 120,
                    "keyscale": "C major",
                    "timesignature": 4,
                }
            ]

            res1 = worker.handle("track.retake", {"track_id": "tr-orig", "at_seconds": 10.0, "take_count": 1})
            deadline = time.time() + 10.0
            while time.time() < deadline:
                st = worker.handle("state", {})
                job1 = next((j for j in st["jobs"] if j["id"] == res1["job_id"]), None)
                if job1 and job1["status"] != "running":
                    break
                time.sleep(0.05)
            first_retake = next(t for t in st["tracks"] if t["id"] != "tr-orig")
            self.assertEqual(first_retake["title"], "Midnight Synth (Retake @0:10)")
            self.assertEqual(first_retake["base_title"], "Midnight Synth (Retake @0:10)")

            # Chained retake on the retake track (with duration override for > 16s)
            with worker._lock:
                for t in worker.tracks:
                    if t["id"] == first_retake["id"]:
                        t["duration_seconds"] = 30.0
            res2 = worker.handle("track.retake", {"track_id": first_retake["id"], "at_seconds": 15.0, "take_count": 2})
            deadline = time.time() + 10.0
            while time.time() < deadline:
                st2 = worker.handle("state", {})
                job2 = next((j for j in st2["jobs"] if j["id"] == res2["job_id"]), None)
                if job2 and job2["status"] != "running":
                    break
                time.sleep(0.05)
            chained_tracks = [t for t in st2["tracks"] if t.get("parent_track_id") == first_retake["id"]]
            self.assertEqual(len(chained_tracks), 2)
            self.assertEqual(chained_tracks[0]["title"], "Midnight Synth (Retake @0:15) · Take A")
            self.assertEqual(chained_tracks[1]["title"], "Midnight Synth (Retake @0:15) · Take B")
            self.assertEqual(chained_tracks[0]["base_title"], "Midnight Synth (Retake @0:15)")
        finally:
            worker.shutdown()

    def test_fixture_retake_cancel_sets_cancelled_status_without_writing_track(self) -> None:
        worker = StudioWorker(home_dir=self.tmp_dir / "home_cancel", fixture_mode=True)
        try:
            wav = worker.manager.paths.tracks_dir / "cancel_base.wav"
            _generate_fixture_wav(wav, duration=6.0, bpm=120)
            worker.tracks = [
                {
                    "id": "tr-cancel-src",
                    "session_id": "fixture-cancel",
                    "title": "Cancel Me",
                    "audio_path": str(wav),
                    "duration": 30.0,
                    "duration_seconds": 30.0,
                    "bpm": 120,
                }
            ]
            before_files = set(worker.manager.paths.tracks_dir.iterdir())
            res = worker.handle("track.retake", {"track_id": "tr-cancel-src", "at_seconds": 5.0, "take_count": 2})
            job_id = res["job_id"]
            # Cancel immediately while fixture sleep (0.2s) is in flight
            worker.handle("job.cancel", {"job_id": job_id})

            deadline = time.time() + 10.0
            job_final = None
            while time.time() < deadline:
                st = worker.handle("state", {})
                job_final = next((j for j in st["jobs"] if j["id"] == job_id), None)
                if job_final and job_final["status"] != "running":
                    break
                time.sleep(0.05)
            self.assertIsNotNone(job_final)
            assert job_final is not None
            self.assertEqual(job_final["status"], "cancelled")
            self.assertIsNone(job_final["error"])
            self.assertEqual(job_final["message"], "Cancelled")
            self.assertEqual(len(worker.tracks), 1)
            self.assertEqual(set(worker.manager.paths.tracks_dir.iterdir()), before_files)
        finally:
            worker.shutdown()

    def test_cover_status_persists_only_when_available_or_cleared(self) -> None:
        with mock.patch.dict(os.environ, {"TAPE_DECK_NO_AUTOSTART": "1"}):
            worker = StudioWorker(home_dir=self.tmp_dir / "home_cover", fixture_mode=False)
            try:
                with mock.patch.object(
                    worker.manager,
                    "sheetsage2_status",
                    return_value={"available": False, "configured_dir": "", "message": "not found", "raw": {}},
                ):
                    res_bad = worker.handle("cover.status", {"folder": "/bad/sheetsage2"})
                self.assertFalse(res_bad["available"])
                self.assertEqual(worker.settings["sheetsage2_dir"], "")

                with mock.patch.object(
                    worker.manager,
                    "sheetsage2_status",
                    return_value={"available": True, "configured_dir": "/good/sheetsage2", "message": "ok", "raw": {}},
                ):
                    res_ok = worker.handle("cover.status", {"folder": "/good/sheetsage2"})
                self.assertTrue(res_ok["available"])
                self.assertEqual(worker.settings["sheetsage2_dir"], "/good/sheetsage2")

                with mock.patch.object(
                    worker.manager,
                    "sheetsage2_status",
                    return_value={"available": False, "configured_dir": "", "message": "unset", "raw": {}},
                ):
                    worker.handle("cover.status", {"folder": ""})
                self.assertEqual(worker.settings["sheetsage2_dir"], "")
            finally:
                worker.shutdown()

    def test_sanitize_header_filename_strips_ascii_control_chars(self) -> None:
        cleaned = AceMusicManager._sanitize_header_filename("bad\x00\x07\x1f\x7f\r\nname.wav")
        self.assertEqual(cleaned, "badname.wav")

    def test_worker_style_build_variation_rpc(self) -> None:
        worker = StudioWorker(home_dir=self.tmp_dir / "home_style_var", fixture_mode=True)
        try:
            wav = worker.manager.paths.tracks_dir / "ref_rpc.wav"
            _generate_fixture_wav(wav, duration=6.0, bpm=120)
            rev = worker.handle("style.reverse", {"audio_path": str(wav)})
            # Force instrumental mode on short fixture wav so we can exercise music variations
            rev_music = {
                **rev,
                "recommended_mode": "instrumental",
                "recommended_preset_id": "44-citypop-tokyo-sunset",
                "recommended_duration": 95,
                "bpm": 112,
                "key_label": "F major",
                "key_scale": "major",
            }
            v_faithful = worker.handle("style.buildVariation", {"reverse_result": rev_music})
            self.assertEqual(v_faithful["variation_mode"], "faithful")
            self.assertEqual(v_faithful["take_strategy"], "twin-seeds")
            self.assertFalse(v_faithful["recommended_abc"])

            v_twist = worker.handle(
                "style.buildVariation",
                {
                    "reverse_result": rev_music,
                    "variation_mode": "fresh-twist",
                    "bridge_solo": "muted jazz trumpet solo",
                    "macro_id": "epic-cinema",
                },
            )
            self.assertEqual(v_twist["variation_mode"], "fresh-twist")
            self.assertEqual(v_twist["bridge_solo"], "muted jazz trumpet solo")
            self.assertEqual(v_twist["take_strategy"], "safe-vs-creative")

            v_mashup = worker.handle(
                "style.buildVariation",
                {
                    "reverse_result": rev_music,
                    "variation_mode": "mashup",
                    "target_ensemble_id": "nes-2a03-chip",
                    "blueprint_id": "short-clip",
                },
            )
            self.assertEqual(v_mashup["variation_mode"], "mashup")
            self.assertEqual(v_mashup["target_ensemble_id"], "nes-2a03-chip")
            self.assertIn("nes-2a03-chip", v_mashup["suggested_blocks"])
            self.assertLessEqual(v_mashup["recommended_duration"], 50)

            with self.assertRaises(ValueError):
                worker.handle("style.buildVariation", {"variation_mode": "faithful"})
        finally:
            worker.shutdown()


class CliParserRetakeCoverReverseTests(unittest.TestCase):
    def test_parse_reverse_subcommand(self) -> None:
        parser = build_parser()
        args = parser.parse_args(
            [
                "reverse",
                "sample.wav",
                "--variation",
                "mashup",
                "--mashup-ensemble",
                "nes-2a03-chip",
                "--bridge-solo",
                "muted jazz trumpet solo",
                "--blueprint",
                "game-bgm-loop",
                "--json",
                "--generate",
                "-d",
                "30",
                "-o",
                "out.flac",
                "-f",
                "flac",
                "--seed",
                "42",
            ]
        )
        self.assertEqual(args.command, "reverse")
        self.assertEqual(args.audio_file, "sample.wav")
        self.assertEqual(args.variation, "mashup")
        self.assertEqual(args.mashup_ensemble, "nes-2a03-chip")
        self.assertEqual(args.bridge_solo, "muted jazz trumpet solo")
        self.assertEqual(args.blueprint, "game-bgm-loop")
        self.assertTrue(args.json)
        self.assertTrue(args.generate)
        self.assertEqual(args.duration, 30.0)
        self.assertEqual(args.output, "out.flac")
        self.assertEqual(args.format, "flac")
        self.assertEqual(args.seed, 42)

        # Default variation mode must be faithful; default provider is auto and --cli inherits saved setting
        args_default = parser.parse_args(["reverse", "sample.wav"])
        self.assertEqual(args_default.variation, "faithful")
        self.assertEqual(args_default.provider, "auto")
        self.assertIsNone(args_default.cli)
        self.assertFalse(args_default.detect)

        # --detect works without audio_file; --provider & --cli parse cleanly
        args_detect = parser.parse_args(["reverse", "--detect", "--json"])
        self.assertTrue(args_detect.detect)
        self.assertIsNone(args_detect.audio_file)
        self.assertTrue(args_detect.json)

        args_prov = parser.parse_args(["reverse", "sample.wav", "--provider", "cli", "--cli", "agy"])
        self.assertEqual(args_prov.provider, "cli")
        self.assertEqual(args_prov.cli, "agy")
        self.assertIsNone(args_prov.priority)

        # New V6.3 canonical provider aliases and --priority flag
        args_lt = parser.parse_args(["reverse", "sample.wav", "--provider", "local-tagger"])
        self.assertEqual(args_lt.provider, "local-tagger")
        args_lc = parser.parse_args(["reverse", "sample.wav", "--provider", "local-cli"])
        self.assertEqual(args_lc.provider, "local-cli")
        args_prio = parser.parse_args(
            ["reverse", "sample.wav", "--priority", "local-cli,openai-compatible,local-tagger"]
        )
        self.assertEqual(args_prio.priority, "local-cli,openai-compatible,local-tagger")

    def test_cli_reverse_detect_flag_exits_zero(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ace-cli-detect-") as tmp:
            out_buf = io.StringIO()
            err_buf = io.StringIO()
            fake_clis = {
                "available": [
                    {"id": "agy", "binary": "/usr/local/bin/agy", "native_audio": True, "label": "Antigravity CLI (agy)"}
                ],
                "preferred": "agy",
                "checked": ["agy", "claude", "codex"],
            }
            with (
                mock.patch.dict(os.environ, {"TAPE_DECK_HOME": str(Path(tmp) / "home")}),
                mock.patch("tape_deck.style_reverse.detect_local_ai_clis", return_value=fake_clis),
                redirect_stdout(out_buf),
                redirect_stderr(err_buf),
            ):
                rc = cli_main(["reverse", "--detect", "--json"])
            self.assertEqual(rc, 0, err_buf.getvalue())
            parsed = json.loads(out_buf.getvalue())
            self.assertEqual(parsed["cli"]["preferred"], "agy")
            self.assertIn("provider", parsed["tagger"])

            # Plain text output also exits 0
            out_txt = io.StringIO()
            with (
                mock.patch.dict(os.environ, {"TAPE_DECK_HOME": str(Path(tmp) / "home")}),
                mock.patch("tape_deck.style_reverse.detect_local_ai_clis", return_value=fake_clis),
                redirect_stdout(out_txt),
            ):
                rc_txt = cli_main(["reverse", "--detect"])
            self.assertEqual(rc_txt, 0)
            self.assertIn("Antigravity CLI (agy)", out_txt.getvalue())

    def test_worker_v63_capabilities_test_provider_and_reverse_auto_routing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ace-worker-v63-") as tmp:
            tmp_dir = Path(tmp)
            # 1. Fixture mode defaults & RPCs
            worker = StudioWorker(home_dir=tmp_dir / "home_fix", fixture_mode=True)
            try:
                st = worker.handle("state", {})
                self.assertEqual(
                    st["settings"]["style_reverse_priority"],
                    ["local-tagger", "local-cli", "openai-compatible"],
                )
                self.assertEqual(
                    st["settings"]["style_reverse_enabled"],
                    {"local-tagger": True, "local-cli": False, "openai-compatible": False},
                )
                self.assertEqual(st["settings"]["style_reverse_provider"], "local-tagger")
                self.assertEqual(st["settings"]["style_reverse_cli"], "auto")
                self.assertIn("reverse_capabilities", st["setup"])
                self.assertIn("cli", st["setup"]["reverse_capabilities"])
                self.assertIn("tagger", st["setup"]["reverse_capabilities"])

                # Persist reordered style_reverse_priority & style_reverse_enabled + cli
                st2 = worker.handle(
                    "setup.set",
                    {
                        "style_reverse_cli": "agy",
                        "style_reverse_priority": ["local-cli", "openai-compatible", "local-tagger"],
                        "style_reverse_enabled": {
                            "local-tagger": False,  # forced True by normalizer
                            "local-cli": True,
                            "openai-compatible": True,
                        },
                    },
                )
                self.assertEqual(st2["settings"]["style_reverse_cli"], "agy")
                self.assertEqual(
                    st2["settings"]["style_reverse_priority"],
                    ["local-cli", "openai-compatible", "local-tagger"],
                )
                self.assertEqual(
                    st2["settings"]["style_reverse_enabled"],
                    {"local-tagger": True, "local-cli": True, "openai-compatible": True},
                )
                self.assertEqual(st2["settings"]["style_reverse_provider"], "local-cli")

                # Reload from disk confirms persistence
                worker_reloaded = StudioWorker(home_dir=tmp_dir / "home_fix", fixture_mode=True)
                try:
                    self.assertEqual(
                        worker_reloaded.settings["style_reverse_priority"],
                        ["local-cli", "openai-compatible", "local-tagger"],
                    )
                    self.assertEqual(
                        worker_reloaded.settings["style_reverse_enabled"],
                        {"local-tagger": True, "local-cli": True, "openai-compatible": True},
                    )
                    self.assertEqual(worker_reloaded.settings["style_reverse_provider"], "local-cli")
                finally:
                    worker_reloaded.shutdown()

                # style.capabilities fresh probe
                fake_clis = {
                    "available": [
                        {"id": "agy", "binary": "/fake/agy", "native_audio": True, "label": "Antigravity CLI (agy)"}
                    ],
                    "preferred": "agy",
                    "checked": ["agy", "claude", "codex"],
                }
                with mock.patch("tape_deck.worker.detect_local_ai_clis", return_value=fake_clis):
                    caps = worker.handle("style.capabilities", {})
                    self.assertEqual(caps["cli"]["preferred"], "agy")
                    self.assertIn("tagger", caps)

                    # style.testProvider for auto / local-cli / local-tagger / local-mir
                    tp_auto = worker.handle("style.testProvider", {"provider": "auto"})
                    self.assertTrue(tp_auto["ok"])
                    self.assertEqual(tp_auto["cli"], "agy")

                    tp_lcli = worker.handle("style.testProvider", {"provider": "local-cli"})
                    self.assertTrue(tp_lcli["ok"])
                    self.assertEqual(tp_lcli["cli"], "agy")

                    tp_local = worker.handle("style.testProvider", {"provider": "local-mir"})
                    self.assertTrue(tp_local["ok"])

                    tp_tagger = worker.handle("style.testProvider", {"provider": "local-tagger"})
                    self.assertTrue(tp_tagger["ok"])

                # style.testProvider with no CLIs falls back cleanly for auto, fails for explicit cli
                empty_clis = {"available": [], "preferred": None, "checked": ["agy", "claude", "codex"]}
                with mock.patch("tape_deck.worker.detect_local_ai_clis", return_value=empty_clis):
                    tp_fb = worker.handle("style.testProvider", {"provider": "auto"})
                    self.assertTrue(tp_fb["ok"])
                    self.assertIsNone(tp_fb["cli"])

                    tp_missing = worker.handle("style.testProvider", {"provider": "cli", "cli": "claude"})
                    self.assertFalse(tp_missing["ok"])

                # style.reverse in fixture_mode must disable local-cli even when enabled in settings
                wav = worker.manager.paths.tracks_dir / "fix_ref.wav"
                _generate_fixture_wav(wav, duration=4.0, bpm=120)
                with mock.patch("tape_deck.style_reverse.analyze_reference_audio", return_value={"analyzer": "local-mir"}) as mock_ana:
                    worker.handle("style.reverse", {"audio_path": str(wav)})
                mock_ana.assert_called_once()
                _, kw = mock_ana.call_args
                self.assertFalse(kw["pipeline_config"]["enabled"]["local-cli"])
                self.assertTrue(kw["pipeline_config"]["enabled"]["local-tagger"])
            finally:
                worker.shutdown()

            # 2. Legacy settings migration: openai-compatible with api_base+model -> prioritized #1
            legacy_api_home = tmp_dir / "home_legacy_api"
            legacy_api_home.mkdir(parents=True, exist_ok=True)
            (legacy_api_home / "studio_settings.json").write_text(
                json.dumps({
                    "style_reverse_provider": "openai-compatible",
                    "style_reverse_api_base": "http://127.0.0.1:9999/v1",
                    "style_reverse_model": "Qwen/Qwen2.5-Omni-7B",
                }),
                encoding="utf-8",
            )
            worker_leg = StudioWorker(home_dir=legacy_api_home, fixture_mode=True)
            try:
                self.assertEqual(
                    worker_leg.settings["style_reverse_priority"],
                    ["openai-compatible", "local-tagger", "local-cli"],
                )
                self.assertTrue(worker_leg.settings["style_reverse_enabled"]["openai-compatible"])
                self.assertFalse(worker_leg.settings["style_reverse_enabled"]["local-cli"])
                self.assertEqual(worker_leg.settings["style_reverse_provider"], "openai-compatible")
            finally:
                worker_leg.shutdown()

            # 3. Normal mode (fixture_mode=False): default local-tagger #1, reordered pipeline, and single-run overrides
            with mock.patch.dict(os.environ, {"TAPE_DECK_NO_AUTOSTART": "1"}):
                worker_real = StudioWorker(home_dir=tmp_dir / "home_real", fixture_mode=False)
                try:
                    wav_real = worker_real.manager.paths.tracks_dir / "real_ref.wav"
                    _generate_fixture_wav(wav_real, duration=4.0, bpm=120)
                    worker_real.handle(
                        "setup.set",
                        {
                            "style_reverse_api_base": "http://127.0.0.1:9999/v1",
                            "style_reverse_api_key": "sk-saved-key",
                            "style_reverse_model": "Qwen/Qwen2.5-Omni-7B",
                        },
                    )

                    # Default -> pipeline_config has local-tagger #1 and CLI/API disabled
                    with mock.patch("tape_deck.style_reverse.analyze_reference_audio", return_value={"analyzer": "local-mir"}) as mock_ana:
                        worker_real.handle("style.reverse", {"audio_path": str(wav_real)})
                    _, kw_def = mock_ana.call_args
                    pc_def = kw_def["pipeline_config"]
                    self.assertEqual(pc_def["priority"], ["local-tagger", "local-cli", "openai-compatible"])
                    self.assertEqual(
                        pc_def["enabled"],
                        {"local-tagger": True, "local-cli": False, "openai-compatible": False},
                    )

                    # Explicit provider_override='cli' + cli_override='codex' -> local-cli prioritized & enabled
                    with mock.patch("tape_deck.style_reverse.analyze_reference_audio", return_value={"analyzer": "cli:codex+mir"}) as mock_ana:
                        worker_real.handle(
                            "style.reverse",
                            {"audio_path": str(wav_real), "provider_override": "cli", "cli_override": "codex"},
                        )
                    _, kw_cli = mock_ana.call_args
                    pc_cli = kw_cli["pipeline_config"]
                    self.assertEqual(pc_cli["priority"][0], "local-cli")
                    self.assertTrue(pc_cli["enabled"]["local-cli"])
                    self.assertEqual(pc_cli["cli_id"], "codex")

                    # Explicit provider_override='openai-compatible' uses saved API settings
                    with mock.patch("tape_deck.style_reverse.analyze_reference_audio", return_value={"analyzer": "multimodal+mir"}) as mock_ana:
                        worker_real.handle(
                            "style.reverse",
                            {"audio_path": str(wav_real), "provider_override": "openai-compatible"},
                        )
                    _, kw_api = mock_ana.call_args
                    pc_api = kw_api["pipeline_config"]
                    self.assertEqual(pc_api["priority"][0], "openai-compatible")
                    self.assertTrue(pc_api["enabled"]["openai-compatible"])
                    self.assertEqual(pc_api["multimodal_config"]["api_key"], "sk-saved-key")
                    self.assertEqual(pc_api["multimodal_config"]["model"], "Qwen/Qwen2.5-Omni-7B")

                    # Reordered saved priority persists and routes directly in style.reverse
                    worker_real.handle(
                        "setup.set",
                        {
                            "style_reverse_priority": ["local-cli", "openai-compatible", "local-tagger"],
                            "style_reverse_enabled": {
                                "local-tagger": True,
                                "local-cli": True,
                                "openai-compatible": True,
                            },
                        },
                    )
                    with mock.patch("tape_deck.style_reverse.analyze_reference_audio", return_value={"analyzer": "cli:agy+mir"}) as mock_ana:
                        worker_real.handle("style.reverse", {"audio_path": str(wav_real)})
                    _, kw_saved = mock_ana.call_args
                    self.assertEqual(
                        kw_saved["pipeline_config"]["priority"],
                        ["local-cli", "openai-compatible", "local-tagger"],
                    )
                    self.assertEqual(
                        kw_saved["pipeline_config"]["enabled"],
                        {"local-tagger": True, "local-cli": True, "openai-compatible": True},
                    )

                    # provider_override='local-mir' overrides even when CLI/API are enabled in saved settings
                    with mock.patch("tape_deck.style_reverse.analyze_reference_audio", return_value={"analyzer": "local-mir"}) as mock_ana:
                        worker_real.handle("style.reverse", {"audio_path": str(wav_real), "provider_override": "local-mir"})
                    _, kw_local = mock_ana.call_args
                    self.assertEqual(kw_local["pipeline_config"]["priority"][0], "local-tagger")

                    # style.testProvider for openai-compatible reuses saved API key when omitted
                    with mock.patch(
                        "tape_deck.worker.test_openai_compatible_provider",
                        return_value={"ok": True, "message": "Connected", "latency_ms": 12},
                    ) as mock_test_api:
                        tp_api = worker_real.handle("style.testProvider", {"provider": "openai-compatible"})
                    self.assertTrue(tp_api["ok"])
                    mock_test_api.assert_called_once_with(
                        api_base="http://127.0.0.1:9999/v1",
                        api_key="sk-saved-key",
                        model="Qwen/Qwen2.5-Omni-7B",
                        timeout=10.0,
                    )
                finally:
                    worker_real.shutdown()

    def test_cli_reverse_default_local_tagger_and_priority_flags(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ace-cli-prio-") as tmp:
            tmp_dir = Path(tmp)
            ref = tmp_dir / "ref_prio.wav"
            _generate_fixture_wav(ref, duration=4.0, bpm=120)
            captured: list[dict[str, Any]] = []

            def _fake_analyze(_path: Path, *, pipeline_config: dict[str, Any] | None = None, **_kw: Any) -> dict[str, Any]:
                captured.append(dict(pipeline_config or {}))
                return {
                    "analyzer": "local-mir",
                    "recommended_mode": "instrumental",
                    "bpm": 120,
                    "key_label": "C major",
                    "prompt_en": "Bright C major synth-pop instrumental with crisp drums.",
                    "prompt_zh": "C 大调明亮合成流行纯音乐。",
                }

            # 1. Default flags -> local-tagger #1 (only local-tagger enabled)
            out1 = io.StringIO()
            with (
                mock.patch.dict(os.environ, {"TAPE_DECK_HOME": str(tmp_dir / "home")}),
                mock.patch("tape_deck.style_reverse.analyze_reference_audio", side_effect=_fake_analyze),
                redirect_stdout(out1),
            ):
                rc1 = cli_main(["reverse", str(ref), "--json"])
            self.assertEqual(rc1, 0)
            self.assertEqual(captured[-1]["priority"], ["local-tagger", "local-cli", "openai-compatible"])
            self.assertEqual(
                captured[-1]["enabled"],
                {"local-tagger": True, "local-cli": False, "openai-compatible": False},
            )

            # 2. --provider cli -> local-cli #1
            out2 = io.StringIO()
            with (
                mock.patch.dict(os.environ, {"TAPE_DECK_HOME": str(tmp_dir / "home")}),
                mock.patch("tape_deck.style_reverse.analyze_reference_audio", side_effect=_fake_analyze),
                redirect_stdout(out2),
            ):
                rc2 = cli_main(["reverse", str(ref), "--provider", "cli", "--cli", "agy", "--json"])
            self.assertEqual(rc2, 0)
            self.assertEqual(captured[-1]["priority"][0], "local-cli")
            self.assertTrue(captured[-1]["enabled"]["local-cli"])
            self.assertEqual(captured[-1]["cli_id"], "agy")

            # 3. --priority local-cli,openai-compatible,local-tagger -> all 3 enabled in exact order
            out3 = io.StringIO()
            with (
                mock.patch.dict(os.environ, {"TAPE_DECK_HOME": str(tmp_dir / "home")}),
                mock.patch("tape_deck.style_reverse.analyze_reference_audio", side_effect=_fake_analyze),
                redirect_stdout(out3),
            ):
                rc3 = cli_main(
                    ["reverse", str(ref), "--priority", "local-cli,openai-compatible,local-tagger", "--json"]
                )
            self.assertEqual(rc3, 0)
            self.assertEqual(
                captured[-1]["priority"],
                ["local-cli", "openai-compatible", "local-tagger"],
            )
            self.assertEqual(
                captured[-1]["enabled"],
                {"local-tagger": True, "local-cli": True, "openai-compatible": True},
            )

    def test_cli_reverse_variation_json_and_generate(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ace-cli-rev-var-") as tmp:
            tmp_dir = Path(tmp)
            ref = tmp_dir / "ref_12s.wav"
            # Generate 12s WAV so local MIR classifies as music (not SFX)
            sr = 22050
            dur = 12.0
            n = int(sr * dur)
            import array as _arr
            import math as _math
            import wave as _wave

            pcm = _arr.array("h", [0] * (n * 2))
            for i in range(n):
                t = i / sr
                env = min(1.0, (t % 0.5) / 0.01) * _math.exp(-(t % 0.5) * 6.0)
                val = int(env * 16000 * (0.5 * _math.sin(2 * _math.pi * 261.63 * t) + 0.5 * _math.sin(2 * _math.pi * 329.63 * t)))
                pcm[i * 2] = val
                pcm[i * 2 + 1] = val
            with _wave.open(str(ref), "wb") as wf:
                wf.setnchannels(2)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(pcm.tobytes())

            # 1. CPU-only JSON mode with --variation mashup --mashup-ensemble nes-2a03-chip
            out_buf = io.StringIO()
            err_buf = io.StringIO()
            with (
                mock.patch.dict(
                    os.environ,
                    {"TAPE_DECK_HOME": str(tmp_dir / "home"), "TAPE_DECK_DISABLE_CLI_REVERSE": "1"},
                ),
                mock.patch.object(AceMusicManager, "start_service") as start_mock,
                redirect_stdout(out_buf),
                redirect_stderr(err_buf),
            ):
                rc = cli_main(
                    [
                        "reverse",
                        str(ref),
                        "--variation",
                        "mashup",
                        "--mashup-ensemble",
                        "nes-2a03-chip",
                        "--blueprint",
                        "short-clip",
                        "--allow-fallback",
                        "--json",
                    ]
                )
            self.assertEqual(rc, 0, err_buf.getvalue())
            start_mock.assert_not_called()
            parsed = json.loads(out_buf.getvalue())
            self.assertEqual(parsed["variation_mode"], "mashup")
            self.assertEqual(parsed["target_ensemble_id"], "nes-2a03-chip")
            self.assertIn("nes-2a03-chip", parsed["suggested_blocks"])
            self.assertIn("energy_curve", parsed)
            self.assertIn("segment_profile", parsed)
            self.assertIn("detected_instrument_roles", parsed)

            # 2. --variation fresh-twist --bridge-solo with --generate calls mock server cleanly
            state = _MockAceState()
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _make_mock_handler(state))
            port = server.server_address[1]
            t_srv = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
            t_srv.start()
            try:
                out_mp3 = tmp_dir / "twist_out.mp3"
                out_buf2 = io.StringIO()
                err_buf2 = io.StringIO()
                with (
                    mock.patch.dict(
                        os.environ,
                        {"TAPE_DECK_HOME": str(tmp_dir / "home"), "TAPE_DECK_DISABLE_CLI_REVERSE": "1"},
                    ),
                    redirect_stdout(out_buf2),
                    redirect_stderr(err_buf2),
                ):
                    rc2 = cli_main(
                        [
                            "--host",
                            f"http://127.0.0.1:{port}",
                            "reverse",
                            str(ref),
                            "--variation",
                            "fresh-twist",
                            "--bridge-solo",
                            "muted jazz trumpet solo",
                            "--generate",
                            "--seed",
                            "888",
                            "-o",
                            str(out_mp3),
                            "--allow-fallback",
                            "--json",
                        ]
                    )
                self.assertEqual(rc2, 0, err_buf2.getvalue())
                parsed2 = json.loads(out_buf2.getvalue())
                self.assertEqual(parsed2["analysis"]["variation_mode"], "fresh-twist")
                self.assertEqual(parsed2["analysis"]["bridge_solo"], "muted jazz trumpet solo")
                self.assertEqual(len(state.generate_requests), 1)
                gen_req = state.generate_requests[0]
                self.assertIn("muted jazz trumpet solo", gen_req.get("lyrics", ""))
                self.assertFalse(gen_req.get("abc"))
            finally:
                server.shutdown()
                server.server_close()
                t_srv.join(timeout=3.0)

    def test_parse_retake_subcommand(self) -> None:
        parser = build_parser()
        args = parser.parse_args(
            [
                "retake",
                "sess_abc",
                "--at",
                "16.25",
                "--seed",
                "999",
                "-f",
                "wav",
                "-o",
                "retake.wav",
                "--json",
            ]
        )
        self.assertEqual(args.command, "retake")
        self.assertEqual(args.session_id, "sess_abc")
        self.assertEqual(args.at, 16.25)
        self.assertEqual(args.seed, 999)
        self.assertEqual(args.format, "wav")
        self.assertEqual(args.output, "retake.wav")
        self.assertTrue(args.json)

    def test_parse_cover_subcommand(self) -> None:
        parser = build_parser()
        args = parser.parse_args(
            [
                "cover",
                "vocal_demo.mp3",
                "Cyberpunk synthwave remix",
                "--transpose",
                "-3",
                "--octave",
                "1",
                "-d",
                "45",
                "--seed",
                "77",
                "-f",
                "mp3",
                "-o",
                "remix.mp3",
                "--json",
            ]
        )
        self.assertEqual(args.command, "cover")
        self.assertEqual(args.audio_file, "vocal_demo.mp3")
        self.assertEqual(args.prompt, "Cyberpunk synthwave remix")
        self.assertEqual(args.transpose, -3)
        self.assertEqual(args.octave, 1)
        self.assertEqual(args.duration, 45.0)
        self.assertEqual(args.seed, 77)
        self.assertEqual(args.format, "mp3")
        self.assertEqual(args.output, "remix.mp3")
        self.assertTrue(args.json)


if __name__ == "__main__":
    unittest.main()
