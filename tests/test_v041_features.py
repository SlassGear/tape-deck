"""Unit tests for acemusic v0.4.1 backend client methods, worker RPCs (fixture mode), and CLI commands."""

from __future__ import annotations

import argparse
import http.server
import json
import os
import stat
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
import wave
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tape_deck.cli import build_parser
from tape_deck.client import AceMusicError, AceMusicManager, ProjectPaths
from tape_deck.worker import StudioWorker, _generate_fixture_wav


FAKE_OGG_BYTES = b"OggS\x00\x02\x00\x00\x00\x00\x00\x00\x00\x00fake-ogg-vorbis-payload" * 4
FAKE_MP3_BYTES = b"ID3\x03\x00\x00\x00\x00\x00\x21fake-mp3-audio-payload" * 4
FAKE_WAV_BYTES = (
    b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00"
    b"\x44\xac\x00\x00\x88\x58\x01\x00\x02\x00\x10\x00data\x00\x00\x00\x00"
)


class _MockV041State:
    def __init__(self) -> None:
        self.generate_bodies: list[dict[str, Any]] = []
        self.retake_calls: list[tuple[str, dict[str, Any]]] = []
        self.song_meta_calls: list[tuple[str, dict[str, Any]]] = []
        self.encode_calls: list[str] = []
        self.stems_start_calls: list[tuple[str, dict[str, Any]]] = []
        self.stems_cancel_calls: list[str] = []
        self.stems_save_calls: list[tuple[str, dict[str, Any]]] = []
        self.downloaded_paths: list[str] = []


def _make_v041_handler(state: _MockV041State):
    class MockV041Handler(http.server.BaseHTTPRequestHandler):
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

            if path == "/api/identity":
                self._send_json(200, {"name": "acemusic", "version": "0.4.1"})
                return
            if path == "/api/info":
                self._send_json(200, {"readiness": "ready", "busy": False, "queued": [], "running": []})
                return
            if path == "/api/launch":
                self._send_json(200, {"pid": 4242})
                return

            if path.startswith("/api/sessions/") and path.endswith("/events"):
                self._send_json(
                    200,
                    {
                        "status": "complete",
                        "events": [
                            {"seq": 1, "event": "status", "seed": 777},
                            {
                                "seq": 2,
                                "event": "metadata",
                                "metadata": {
                                    "bpm": 118,
                                    "keyscale": "D minor",
                                    "timesignature": 4,
                                    "duration": 20,
                                    "caption": "Mock v0.4.1 track",
                                },
                            },
                            {"seq": 3, "event": "audio", "end": 48000 * 20, "sample_rate": 48000},
                        ],
                    },
                )
                return

            if path.startswith("/api/sessions/") and path.endswith("/stems"):
                self._send_json(
                    200,
                    {
                        "status": "complete",
                        "model": "htdemucs-6s",
                        "stems": ["drums", "bass", "other", "vocals", "guitar", "piano"],
                    },
                )
                return

            if path.startswith("/api/sessions/") and "/stems/" in path and "/audio." in path:
                state.downloaded_paths.append(path)
                if path.endswith(".ogg"):
                    self._send_bytes(200, FAKE_OGG_BYTES, "audio/ogg")
                elif path.endswith(".mp3"):
                    self._send_bytes(200, FAKE_MP3_BYTES, "audio/mpeg")
                else:
                    self._send_bytes(200, FAKE_WAV_BYTES, "audio/wav")
                return

            if path.startswith("/api/sessions/") and path.endswith("/ogg"):
                state.downloaded_paths.append(path)
                self._send_bytes(200, FAKE_OGG_BYTES, "audio/ogg")
                return
            if path.startswith("/api/sessions/") and path.endswith("/mp3"):
                state.downloaded_paths.append(path)
                self._send_bytes(200, FAKE_MP3_BYTES, "audio/mpeg")
                return
            if path.startswith("/api/sessions/") and path.endswith("/wav"):
                state.downloaded_paths.append(path)
                self._send_bytes(200, FAKE_WAV_BYTES, "audio/wav")
                return

            self._send_json(404, {"error": f"Not found: {path}"})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length > 0 else b""
            body = json.loads(raw.decode("utf-8")) if raw else {}

            if path == "/api/sessions":
                state.generate_bodies.append(body)
                self._send_json(
                    200,
                    {"id": "gen_v041_001", "status": "running", "options": {"seed": body.get("seed", 777)}},
                )
                return

            if path.startswith("/api/sessions/") and path.endswith("/retake"):
                sid = urllib.parse.unquote(path[len("/api/sessions/") : -len("/retake")])
                state.retake_calls.append((sid, body))
                self._send_json(200, {"session_id": "edit_v041_002", "status": "running"})
                return

            if path.startswith("/api/sessions/") and path.endswith("/song"):
                sid = urllib.parse.unquote(path[len("/api/sessions/") : -len("/song")])
                state.song_meta_calls.append((sid, body))
                self._send_json(200, {"ok": True, "session_id": sid, **body})
                return

            if path.startswith("/api/sessions/") and path.endswith("/encode"):
                sid = urllib.parse.unquote(path[len("/api/sessions/") : -len("/encode")])
                state.encode_calls.append(sid)
                self._send_json(200, {"session_id": sid, "frames": 512, "seconds": 20.48})
                return

            if path.startswith("/api/sessions/") and path.endswith("/stems"):
                sid = urllib.parse.unquote(path[len("/api/sessions/") : -len("/stems")])
                state.stems_start_calls.append((sid, body))
                self._send_json(200, {"status": "running", "model": body.get("model", "htdemucs-6s")})
                return

            if path.startswith("/api/sessions/") and path.endswith("/stems/cancel"):
                sid = urllib.parse.unquote(path[len("/api/sessions/") : -len("/stems/cancel")])
                state.stems_cancel_calls.append(sid)
                self._send_json(200, {"status": "cancelled"})
                return

            if path.startswith("/api/sessions/") and path.endswith("/stems/save"):
                sid = urllib.parse.unquote(path[len("/api/sessions/") : -len("/stems/save")])
                state.stems_save_calls.append((sid, body))
                self._send_json(200, {"session_id": "mix_v041_003", "ok": True})
                return

            self._send_json(404, {"error": f"Not found: {path}"})

    return MockV041Handler


class TestRuntimeVersionSelection(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="td-v041-rt-")
        self.root = Path(self._tmp.name)
        self.paths = ProjectPaths.discover(root=self.root)
        self.paths.ensure_dirs()
        self.mgr = AceMusicManager(paths=self.paths)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _create_fake_venv(self, hash_name: str, *, mtime: float, pyproject_version: str | None = None) -> Path:
        py_rel = Path("venv/Scripts/python.exe") if sys.platform == "win32" else Path("venv/bin/python")
        py_path = self.paths.runtime_dir / hash_name / py_rel
        py_path.parent.mkdir(parents=True, exist_ok=True)
        py_path.write_text("#!/bin/sh\n", encoding="utf-8")
        ready = self.paths.runtime_dir / hash_name / "ready"
        ready.touch()
        for path in (py_path, ready):
            os.utime(path, (mtime, mtime))
        if pyproject_version is not None:
            proj = self.paths.runtime_dir / hash_name / "project" / "pyproject.toml"
            proj.parent.mkdir(parents=True, exist_ok=True)
            proj.write_text(f'[project]\nname = "acemusic"\nversion = "{pyproject_version}"\n', encoding="utf-8")
        return py_path

    def test_picks_newest_mtime_venv_over_alphabetically_earlier_stale_venv(self) -> None:
        old_py = self._create_fake_venv("4891aaaa", mtime=1_700_000_000.0)
        new_py = self._create_fake_venv("53c9bbbb", mtime=1_800_000_000.0)
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ACEMUSIC_PYTHON", None)
            with mock.patch.object(self.mgr, "binary_version", return_value=None):
                picked = self.mgr.detect_runtime_python()
        self.assertEqual(picked, new_py)
        self.assertNotEqual(picked, old_py)

    def test_prefers_matching_pyproject_version_over_stale_venv(self) -> None:
        # Even if stale 0.3.2 venv has a newer mtime, matching binary version 0.4.1 wins.
        _stale_py = self._create_fake_venv("4891aaaa", mtime=1_900_000_000.0, pyproject_version="0.3.2")
        matching_py = self._create_fake_venv("53c9bbbb", mtime=1_800_000_000.0, pyproject_version="0.4.1")
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ACEMUSIC_PYTHON", None)
            with mock.patch.object(self.mgr, "binary_version", return_value="0.4.1"):
                picked = self.mgr.detect_runtime_python()
        self.assertEqual(picked, matching_py)

    def test_acemusic_python_env_override_takes_precedence(self) -> None:
        _new_py = self._create_fake_venv("53c9bbbb", mtime=1_800_000_000.0)
        override_py = self.root / "custom_python"
        override_py.write_text("#!/bin/sh\n", encoding="utf-8")
        with mock.patch.dict(os.environ, {"ACEMUSIC_PYTHON": str(override_py)}):
            picked = self.mgr.detect_runtime_python()
        self.assertEqual(picked, override_py)


class TestClientV041HTTP(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="td-v041-http-")
        self.root = Path(self._tmp.name)
        self.state = _MockV041State()
        handler = _make_v041_handler(self.state)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.port = self.server.server_address[1]
        self._server_thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self._server_thread.start()

        self.paths = ProjectPaths.discover(root=self.root)
        self.paths.ensure_dirs()
        self.mgr = AceMusicManager(paths=self.paths, host=f"http://127.0.0.1:{self.port}", port=self.port)

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self._server_thread.join(timeout=5.0)
        self._tmp.cleanup()

    def test_generate_with_hissyfilter_and_ogg(self) -> None:
        out = self.root / "out_gen.ogg"
        res = self.mgr.generate(
            "warm lo-fi rhodes",
            out,
            hissyfilter=0.42,
            audio_format="ogg",
            auto_start=False,
        )
        self.assertEqual(res.audio_format, "ogg")
        self.assertTrue(res.output_path.is_file())
        self.assertEqual(res.output_path.read_bytes(), FAKE_OGG_BYTES)
        self.assertEqual(self.state.generate_bodies[-1].get("hissyfilter"), 0.42)
        self.assertIn("/api/sessions/gen_v041_001/ogg", self.state.downloaded_paths)

        # hissyfilter == 0.0 must NOT be sent in payload
        out2 = self.root / "out_gen2.mp3"
        self.mgr.generate("clean piano", out2, hissyfilter=0.0, audio_format="mp3", auto_start=False)
        self.assertNotIn("hissyfilter", self.state.generate_bodies[-1])

    def test_retake_session_with_hissyfilter_and_ogg(self) -> None:
        out = self.root / "out_retake.ogg"
        res = self.mgr.retake_session(
            "sess_parent",
            10.5,
            out,
            seed=1234,
            hissyfilter=0.3,
            audio_format="ogg",
            auto_start=False,
        )
        self.assertEqual(res.audio_format, "ogg")
        sid, body = self.state.retake_calls[-1]
        self.assertEqual(sid, "sess_parent")
        self.assertEqual(body["seconds"], 10.5)
        self.assertEqual(body["hissyfilter"], 0.3)

    def test_replace_section_modes_and_validation(self) -> None:
        # 1. Replace mode
        out_rep = self.root / "replace.ogg"
        res_rep = self.mgr.replace_section(
            "sess_01",
            5.0,
            12.0,
            out_rep,
            length_seconds=7.0,
            lyrics="[chorus]\nNew chorus line",
            caption="bigger chorus drums",
            next_line=4,
            seed=99,
            hissyfilter=0.5,
            audio_format="ogg",
            auto_start=False,
        )
        sid, body = self.state.retake_calls[-1]
        self.assertEqual(sid, "sess_01")
        self.assertEqual(body["seconds"], 5.0)
        self.assertEqual(body["until"], 12.0)
        self.assertEqual(body["length"], 7.0)
        self.assertEqual(body["lyrics"], "[chorus]\nNew chorus line")
        self.assertEqual(body["caption"], "bigger chorus drums")
        self.assertEqual(body["next_line"], 4)
        self.assertEqual(body["seed"], 99)
        self.assertEqual(body["hissyfilter"], 0.5)
        self.assertEqual(res_rep.audio_format, "ogg")
        meta = json.loads(res_rep.metadata_path.read_text(encoding="utf-8"))
        self.assertEqual(meta["retake_mode"], "section_edit")
        self.assertEqual(meta["section_edit"], {"start": 5.0, "end": 12.0, "length": 7.0})

        # 2. Insert mode (start == end, length > 0)
        out_ins = self.root / "insert.mp3"
        self.mgr.replace_section("sess_01", 8.0, 8.0, out_ins, length_seconds=4.0, seed=100, auto_start=False)
        _, ins_body = self.state.retake_calls[-1]
        self.assertEqual(ins_body["seconds"], 8.0)
        self.assertEqual(ins_body["until"], 8.0)
        self.assertEqual(ins_body["length"], 4.0)

        # 3. Cut mode starting at 0.0 IS allowed (length == 0)
        out_cut = self.root / "cut.mp3"
        self.mgr.replace_section("sess_01", 0.0, 4.0, out_cut, length_seconds=0.0, seed=101, auto_start=False)
        _, cut_body = self.state.retake_calls[-1]
        self.assertEqual(cut_body["seconds"], 0.0)
        self.assertEqual(cut_body["until"], 4.0)
        self.assertEqual(cut_body["length"], 0.0)

        # 4. start == 0 rejected when generating new frames (replace or insert)
        with self.assertRaises(AceMusicError):
            self.mgr.replace_section("sess_01", 0.0, 5.0, self.root / "bad1.mp3", auto_start=False)
        with self.assertRaises(AceMusicError):
            self.mgr.replace_section("sess_01", 0.0, 0.0, self.root / "bad2.mp3", length_seconds=4.0, auto_start=False)
        # 5. end < start rejected
        with self.assertRaises(AceMusicError):
            self.mgr.replace_section("sess_01", 10.0, 5.0, self.root / "bad3.mp3", auto_start=False)

    def test_rerender_session(self) -> None:
        out = self.root / "rerender.ogg"
        res = self.mgr.rerender_session(
            "sess_rr",
            out,
            strength=0.75,
            seed=321,
            caption="warmer analog tape master",
            lyrics="[verse]\nTest",
            hissyfilter=0.25,
            audio_format="ogg",
            auto_start=False,
        )
        sid, body = self.state.retake_calls[-1]
        self.assertEqual(sid, "sess_rr")
        self.assertTrue(body["rerender"])
        self.assertEqual(body["strength"], 0.75)
        self.assertEqual(body["seed"], 321)
        self.assertEqual(body["caption"], "warmer analog tape master")
        self.assertEqual(body["lyrics"], "[verse]\nTest")
        self.assertEqual(body["hissyfilter"], 0.25)
        meta = json.loads(res.metadata_path.read_text(encoding="utf-8"))
        self.assertEqual(meta["retake_mode"], "rerender")
        self.assertEqual(meta["rerender_strength"], 0.75)

        # Invalid strength values (including 0.0, negative, >1.0, NaN, Inf) must be rejected
        for bad_strength in (0.0, -0.1, 1.5, float("nan"), float("inf")):
            with self.assertRaises(AceMusicError):
                self.mgr.rerender_session(
                    "sess_rr",
                    self.root / "bad_rr.mp3",
                    strength=bad_strength,
                    auto_start=False,
                )

    def test_hissyfilter_explicit_zero_preservation_and_strict_bounds(self) -> None:
        # Invalid hissyfilter values rejected instead of clamped
        for bad_hf in (-0.1, 1.1, float("nan"), float("inf")):
            with self.assertRaises(AceMusicError):
                self.mgr.generate("piano", self.root / "bad_hf.mp3", hissyfilter=bad_hf, auto_start=False)
            with self.assertRaises(AceMusicError):
                self.mgr.retake_session("sess_p", 5.0, self.root / "bad_hf.mp3", hissyfilter=bad_hf, auto_start=False)
            with self.assertRaises(AceMusicError):
                self.mgr.replace_section("sess_p", 5.0, 10.0, self.root / "bad_hf.mp3", hissyfilter=bad_hf, auto_start=False)
            with self.assertRaises(AceMusicError):
                self.mgr.rerender_session("sess_p", self.root / "bad_hf.mp3", hissyfilter=bad_hf, auto_start=False)

        # Explicit 0.0 is preserved on retake, replace_section, and rerender_session
        self.mgr.retake_session("sess_p", 5.0, self.root / "rt0.mp3", hissyfilter=0.0, auto_start=False)
        self.assertEqual(self.state.retake_calls[-1][1].get("hissyfilter"), 0.0)

        self.mgr.replace_section("sess_p", 5.0, 10.0, self.root / "rep0.mp3", hissyfilter=0.0, auto_start=False)
        self.assertEqual(self.state.retake_calls[-1][1].get("hissyfilter"), 0.0)

        self.mgr.rerender_session("sess_p", self.root / "rr0.mp3", hissyfilter=0.0, auto_start=False)
        self.assertEqual(self.state.retake_calls[-1][1].get("hissyfilter"), 0.0)

    def test_replace_section_rejects_empty_insert(self) -> None:
        with self.assertRaises(AceMusicError):
            self.mgr.replace_section("sess_01", 5.0, 5.0, self.root / "empty1.mp3", length_seconds=None, auto_start=False)
        with self.assertRaises(AceMusicError):
            self.mgr.replace_section("sess_01", 5.0, 5.0, self.root / "empty2.mp3", length_seconds=0.0, auto_start=False)

    def test_update_song_meta_and_encode_session(self) -> None:
        meta_resp = self.mgr.update_song_meta(
            "sess_enc",
            title="My Upload",
            caption="indie synthpop",
            auto_start=False,
        )
        self.assertTrue(meta_resp["ok"])
        sid, body = self.state.song_meta_calls[-1]
        self.assertEqual(sid, "sess_enc")
        self.assertEqual(body, {"title": "My Upload", "caption": "indie synthpop"})

        enc = self.mgr.encode_session("sess_enc", auto_start=False)
        self.assertEqual(self.state.encode_calls[-1], "sess_enc")
        self.assertEqual(enc["frames"], 512)
        self.assertEqual(enc["seconds"], 20.48)

    def test_stems_http_methods(self) -> None:
        st_start = self.mgr.start_stems("sess_st", model="htdemucs-6s", auto_start=False)
        self.assertEqual(st_start["status"], "running")
        self.assertEqual(self.state.stems_start_calls[-1], ("sess_st", {"model": "htdemucs-6s"}))

        st_get = self.mgr.get_stems("sess_st", auto_start=False)
        self.assertEqual(st_get["status"], "complete")
        self.assertIn("vocals", st_get["stems"])

        stem_out = self.mgr.download_stem(
            "sess_st",
            "vocals",
            self.root / "stems" / "vocals.ogg",
            audio_format="ogg",
            auto_start=False,
        )
        self.assertEqual(stem_out.read_bytes(), FAKE_OGG_BYTES)
        self.assertIn("/api/sessions/sess_st/stems/vocals/audio.ogg", self.state.downloaded_paths)

        saved = self.mgr.save_stems_mix(
            "sess_st",
            [{"name": "vocals", "volume": 1.0}, {"name": "drums", "volume": 0.6}],
            auto_start=False,
        )
        self.assertTrue(saved["ok"])
        self.assertEqual(self.state.stems_save_calls[-1][0], "sess_st")

        cancelled = self.mgr.cancel_stems("sess_st")
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertEqual(self.state.stems_cancel_calls[-1], "sess_st")

    def test_detect_addons_status_and_install_audio_encoder(self) -> None:
        # Initially no addons
        with mock.patch.object(self.mgr, "binary_version", return_value="0.4.1"):
            empty = self.mgr.detect_addons_status()
        self.assertEqual(empty["binary_version"], "0.4.1")
        self.assertFalse(empty["hissyfilter_ready"])
        self.assertFalse(empty["audio_encoder_ready"])

        # Populate hissyfilter + latent_encoder + audio_tokenizer weights
        for sub in ("hissyfilter", "latent_encoder", "audio_tokenizer"):
            d = self.paths.models_dir / sub
            d.mkdir(parents=True, exist_ok=True)
            (d / "model.safetensors").write_bytes(b"weights")

        with mock.patch.object(self.mgr, "binary_version", return_value="0.4.1"):
            ready = self.mgr.detect_addons_status()
        self.assertTrue(ready["hissyfilter_ready"])
        self.assertTrue(ready["audio_encoder_ready"])

        # install_audio_encoder invokes native setup --audio-encoder
        with mock.patch.object(self.mgr, "run_native") as mock_native:
            self.mgr.install_audio_encoder(source="modelscope")
            mock_native.assert_called_once()
            args_called = mock_native.call_args[0][0]
            self.assertEqual(
                args_called,
                ["setup", "--audio-encoder", "--models", str(self.paths.models_dir)],
            )
            # These are on Hugging Face only, so its mirror comes first for those who chose ModelScope.
            self.assertEqual(mock_native.call_args.kwargs["extra_env"], {"HF_ENDPOINT": "https://hf-mirror.com"})


class TestWorkerV041FixtureRPCs(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="td-v041-worker-")
        self.root = Path(self._tmp.name)
        self.worker = StudioWorker(home_dir=self.root, fixture_mode=True)

    def tearDown(self) -> None:
        self.worker.shutdown()
        self._tmp.cleanup()

    def _wait_job(self, job_id: str, timeout: float = 10.0) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            st = self.worker.state()
            job = next((j for j in st["jobs"] if j["id"] == job_id), None)
            if job and job["status"] in ("complete", "failed", "cancelled"):
                return job
            time.sleep(0.05)
        self.fail(f"Job {job_id} did not finish within {timeout}s")

    def _seed_parent_track(self) -> dict[str, Any]:
        st = self.worker.handle(
            "track.generate",
            {
                "prompt": "Warm sunset electric piano groove",
                "title": "Sunset Groove",
                "duration": 4,
                "take_count": 1,
                "format": "ogg",
                "hissyfilter": 0.4,
                "recipe": {"version": 1, "composition": {"bpm": 108, "keyscale": "C major"}},
            },
        )
        job_id = st["jobs"][0]["id"]
        done = self._wait_job(job_id)
        self.assertEqual(done["status"], "complete")
        return done["result"]

    def test_state_engine_capabilities_and_engine_rpcs(self) -> None:
        st = self.worker.state()
        caps = st["engine_capabilities"]
        self.assertEqual(caps["version"], "fixture")
        self.assertTrue(caps["supports_section_edit"])
        self.assertTrue(caps["supports_rerender"])
        self.assertTrue(caps["supports_encode"])
        self.assertTrue(caps["stems_engine_ready"])
        self.assertIn("htdemucs-6s", caps["installed_stem_models"])
        self.assertTrue(len(caps["stem_catalog"]) >= 2)

        up = self.worker.handle("engine.upgrade", {"with_audio_encoder": True})
        self.assertEqual(up["version"], "0.4.1-fixture")
        self.assertEqual(up["state"]["engine_capabilities"]["version"], "0.4.1-fixture")

        enc_inst = self.worker.handle("engine.installAudioEncoder", {"source": "auto"})
        self.assertTrue(enc_inst["state"]["engine_capabilities"]["audio_encoder_ready"])
        self.assertTrue(enc_inst["state"]["engine_capabilities"]["hissyfilter_ready"])

    def test_replace_section_variants_and_rerender(self) -> None:
        parent = self._seed_parent_track()

        # Replace
        rep_resp = self.worker.handle(
            "track.replaceSection",
            {
                "track_id": parent["id"],
                "start_seconds": 1.0,
                "end_seconds": 2.5,
                "length_seconds": 1.5,
                "caption": "Brighter brass fill",
                "hissyfilter": 0.35,
                "format": "ogg",
            },
        )
        rep_job = self._wait_job(rep_resp["job_id"])
        self.assertEqual(rep_job["status"], "complete")
        rep_track = rep_job["result"]
        self.assertEqual(rep_track["take_variant"], "replace")
        self.assertEqual(rep_track["section_edit"], {"start": 1.0, "end": 2.5, "length": 1.5})
        self.assertTrue(Path(rep_track["audio_path"]).is_file())
        # Recipe inherited
        recipe_res = self.worker.handle("track.recipe", {"id": rep_track["id"]})
        self.assertEqual(recipe_res["recipe"]["composition"]["bpm"], 108)

        # Insert (start == end)
        ins_resp = self.worker.handle(
            "track.replaceSection",
            {
                "track_id": parent["id"],
                "start_seconds": 2.0,
                "end_seconds": 2.0,
                "length_seconds": 1.0,
            },
        )
        ins_job = self._wait_job(ins_resp["job_id"])
        self.assertEqual(ins_job["status"], "complete")
        self.assertEqual(ins_job["result"]["take_variant"], "insert")

        # Cut from 0.0 (length == 0 allowed)
        cut_resp = self.worker.handle(
            "track.replaceSection",
            {
                "track_id": parent["id"],
                "start_seconds": 0.0,
                "end_seconds": 1.0,
                "length_seconds": 0.0,
            },
        )
        cut_job = self._wait_job(cut_resp["job_id"])
        self.assertEqual(cut_job["status"], "complete")
        self.assertEqual(cut_job["result"]["take_variant"], "cut")

        # start == 0 rejected for replace
        with self.assertRaises(ValueError):
            self.worker.handle(
                "track.replaceSection",
                {"track_id": parent["id"], "start_seconds": 0.0, "end_seconds": 1.5},
            )
        # start == end with no/zero length rejected
        with self.assertRaises(ValueError):
            self.worker.handle(
                "track.replaceSection",
                {"track_id": parent["id"], "start_seconds": 1.5, "end_seconds": 1.5},
            )
        with self.assertRaises(ValueError):
            self.worker.handle(
                "track.replaceSection",
                {"track_id": parent["id"], "start_seconds": 1.5, "end_seconds": 1.5, "length_seconds": 0.0},
            )

        # Rerender rejects strength == 0.0, negative, >1.0
        for bad_s in (0.0, -0.2, 1.5, float("nan")):
            with self.assertRaises(ValueError):
                self.worker.handle(
                    "track.rerender",
                    {"track_id": parent["id"], "strength": bad_s},
                )

        # Rerender
        rr_resp = self.worker.handle(
            "track.rerender",
            {
                "track_id": parent["id"],
                "strength": 0.65,
                "hissyfilter": 0.2,
                "format": "ogg",
            },
        )
        rr_job = self._wait_job(rr_resp["job_id"])
        self.assertEqual(rr_job["status"], "complete")
        rr_track = rr_job["result"]
        self.assertEqual(rr_track["take_variant"], "rerender")
        self.assertEqual(rr_track["rerender_strength"], 0.65)
        self.assertTrue(Path(rr_track["audio_path"]).is_file())
        rr_recipe = self.worker.handle("track.recipe", {"id": rr_track["id"]})
        self.assertEqual(rr_recipe["recipe"]["composition"]["bpm"], 108)

    def test_encode_upload_enables_editing_and_video_export(self) -> None:
        raw_wav = self.root / "uploaded_demo.wav"
        _generate_fixture_wav(raw_wav, duration=3.0, bpm=110)

        enc_res = self.worker.handle(
            "track.encodeUpload",
            {
                "audio_path": str(raw_wav),
                "title": "Uploaded Demo",
                "caption": "acoustic guitar sketch",
                "lyrics": "[verse]\nHello world",
            },
        )
        enc_track = enc_res["track"]
        self.assertTrue(enc_track["encoded"])
        self.assertTrue(enc_track["session_id"].startswith("fixture-enc-"))
        self.assertTrue(Path(enc_track["audio_path"]).is_file())

        # Replace & Rerender immediately work on the encoded track
        rr = self.worker.handle("track.rerender", {"track_id": enc_track["id"], "strength": 0.4})
        rr_done = self._wait_job(rr["job_id"])
        self.assertEqual(rr_done["status"], "complete")

        # Export Video (MP4)
        mp4_out = self.root / "exported_demo.mp4"
        vid = self.worker.handle(
            "track.exportVideo",
            {
                "track_id": enc_track["id"],
                "output_path": str(mp4_out),
                "style": "waveform",
                "resolution": "1280x720",
            },
        )
        self.assertEqual(Path(vid["video_path"]), mp4_out.resolve())
        self.assertTrue(mp4_out.is_file())
        self.assertGreater(vid["size_bytes"], 0)
        self.assertEqual(vid["style"], "waveform")
        self.assertEqual(vid["resolution"], "1280x720")

    def test_stems_lifecycle_in_fixture_mode(self) -> None:
        parent = self._seed_parent_track()

        # Initial status
        st0 = self.worker.handle("stems.status", {"track_id": parent["id"]})
        self.assertTrue(st0["engine_installed"])
        self.assertIn("htdemucs-6s", st0["installed_models"])
        self.assertEqual(st0["stems"], [])

        # Install 4-stem model
        inst = self.worker.handle("stems.installModel", {"model": "htdemucs"})
        self.assertTrue(inst["installed"])
        self.assertIn("htdemucs", inst["installed_models"])
        self.assertIn("htdemucs", inst["state"]["engine_capabilities"]["installed_stem_models"])

        # Separate 6 stems
        sep6 = self.worker.handle("stems.separate", {"track_id": parent["id"], "model": "htdemucs-6s"})
        self.assertEqual(sep6["model"], "htdemucs-6s")
        self.assertEqual(len(sep6["stems"]), 6)
        names6 = [s["name"] for s in sep6["stems"]]
        self.assertEqual(names6, ["drums", "bass", "other", "vocals", "guitar", "piano"])
        for s in sep6["stems"]:
            p = Path(s["audio_path"])
            self.assertTrue(p.is_file())
            with wave.open(str(p), "rb") as wf:
                self.assertGreater(wf.getnframes(), 0)
            self.assertGreater(s["peak"], 0.0)
            self.assertGreater(s["rms"], 0.0)

        # stems.status now sees the separated stems
        st1 = self.worker.handle("stems.status", {"track_id": parent["id"]})
        self.assertEqual(len(st1["stems"]), 6)

        # Re-separate with 4-stem model (again=True)
        sep4 = self.worker.handle("stems.separate", {"track_id": parent["id"], "model": "htdemucs", "again": True})
        self.assertEqual(len(sep4["stems"]), 4)
        self.assertEqual([s["name"] for s in sep4["stems"]], ["drums", "bass", "other", "vocals"])

        # Save mix
        mix_res = self.worker.handle(
            "stems.saveMix",
            {
                "track_id": parent["id"],
                "tracks": [
                    {"name": "drums", "volume": 1.0},
                    {"name": "bass", "volume": 0.8},
                    {"name": "vocals", "volume": 0.0},
                    {"name": "other", "volume": 0.6},
                ],
                "format": "mp3",
            },
        )
        mix_track = mix_res["track"]
        self.assertEqual(mix_track["take_variant"], "stem_mix")
        self.assertTrue(Path(mix_track["audio_path"]).is_file())
        self.assertTrue(any(t["id"] == mix_track["id"] for t in mix_res["state"]["tracks"]))


class TestCLIV041Parsing(unittest.TestCase):
    def setUp(self) -> None:
        self.parser = build_parser()

    def test_hissyfilter_and_ogg_flags_on_existing_commands(self) -> None:
        ns_gen = self.parser.parse_args(["gen", "warm synthwave", "--hissyfilter", "0.45", "-f", "ogg"])
        self.assertEqual(ns_gen.hissyfilter, 0.45)
        self.assertEqual(ns_gen.format, "ogg")

        ns_mgen = self.parser.parse_args(["musician", "gen", "--preset", "01-8bit-virtuoso", "--hissyfilter", "0.3", "-f", "ogg"])
        self.assertEqual(ns_mgen.hissyfilter, 0.3)
        self.assertEqual(ns_mgen.format, "ogg")

        ns_retake = self.parser.parse_args(["retake", "sess123", "--at", "12.5", "--hissyfilter", "0.2", "-f", "ogg"])
        self.assertEqual(ns_retake.hissyfilter, 0.2)
        self.assertEqual(ns_retake.format, "ogg")

    def test_new_v041_subcommands(self) -> None:
        ns_rep = self.parser.parse_args(
            [
                "replace",
                "sess_abc",
                "--from",
                "10.0",
                "--to",
                "20.0",
                "--length",
                "8.5",
                "--lyrics-file",
                "lyrics.txt",
                "--caption",
                "soaring electric guitar solo",
                "--next-line",
                "5",
                "--seed",
                "42",
                "--hissyfilter",
                "0.4",
                "-f",
                "ogg",
                "-o",
                "out.ogg",
            ]
        )
        self.assertEqual(ns_rep.command, "replace")
        self.assertEqual(ns_rep.session_id, "sess_abc")
        self.assertEqual(ns_rep.from_seconds, 10.0)
        self.assertEqual(ns_rep.to_seconds, 20.0)
        self.assertEqual(ns_rep.length, 8.5)
        self.assertEqual(ns_rep.lyrics_file, "lyrics.txt")
        self.assertEqual(ns_rep.caption, "soaring electric guitar solo")
        self.assertEqual(ns_rep.next_line, 5)
        self.assertEqual(ns_rep.seed, 42)
        self.assertEqual(ns_rep.hissyfilter, 0.4)
        self.assertEqual(ns_rep.format, "ogg")
        self.assertEqual(ns_rep.output, "out.ogg")

        ns_rr = self.parser.parse_args(
            [
                "rerender",
                "sess_abc",
                "--strength",
                "0.5",
                "--seed",
                "99",
                "--caption",
                "cleaner mix",
                "--lyrics-file",
                "v2.txt",
                "--hissyfilter",
                "0.35",
                "-f",
                "flac",
                "-o",
                "remaster.flac",
            ]
        )
        self.assertEqual(ns_rr.command, "rerender")
        self.assertEqual(ns_rr.strength, 0.5)
        self.assertEqual(ns_rr.hissyfilter, 0.35)
        self.assertEqual(ns_rr.format, "flac")

        ns_enc = self.parser.parse_args(
            ["encode", "demo.wav", "--title", "Demo", "--caption", "jazz trio", "--lyrics-file", "l.txt", "--json"]
        )
        self.assertEqual(ns_enc.command, "encode")
        self.assertEqual(ns_enc.audio_file, "demo.wav")
        self.assertEqual(ns_enc.title, "Demo")
        self.assertTrue(ns_enc.json)

        ns_stems = self.parser.parse_args(
            ["stems", "sess_abc", "--model", "htdemucs-6s", "-o", "out_stems", "-f", "ogg", "--json"]
        )
        self.assertEqual(ns_stems.command, "stems")
        self.assertEqual(ns_stems.session_id, "sess_abc")
        self.assertEqual(ns_stems.model, "htdemucs-6s")
        self.assertEqual(ns_stems.format, "ogg")
        self.assertTrue(ns_stems.json)

        ns_stems_inst = self.parser.parse_args(["stems", "--install", "--model", "htdemucs"])
        self.assertTrue(ns_stems_inst.install)
        self.assertIsNone(ns_stems_inst.session_id)

        ns_stems_list = self.parser.parse_args(["stems", "--list", "--json"])
        self.assertTrue(ns_stems_list.list)

        ns_mp4 = self.parser.parse_args(
            ["export-mp4", "song.mp3", "-o", "song.mp4", "--style", "spectrum", "--resolution", "1920x1080", "--json"]
        )
        self.assertEqual(ns_mp4.command, "export-mp4")
        self.assertEqual(ns_mp4.audio_file, "song.mp3")
        self.assertEqual(ns_mp4.output, "song.mp4")
        self.assertEqual(ns_mp4.style, "spectrum")
        self.assertEqual(ns_mp4.resolution, "1920x1080")
        self.assertTrue(ns_mp4.json)

        # Help text polish: export-mp4 --title/--subtitle describe MP4 metadata, not overlay
        sub_actions = [a for a in self.parser._actions if getattr(a, "choices", None) and "export-mp4" in a.choices]
        mp4_help = sub_actions[0].choices["export-mp4"].format_help()
        self.assertIn("MP4 metadata", mp4_help)
        self.assertNotIn("overlay", mp4_help.lower())


class TestReviewHardeningFixes(unittest.TestCase):
    """Regression tests covering all P0, P1, and P2 backend review findings."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="td-v041-hardening-")
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_p0_1_path_traversal_blocked_in_worker_and_cli(self) -> None:
        worker = StudioWorker(home_dir=self.root, fixture_mode=True)
        try:
            # stems.status rejects traversal track_id
            for bad_tid in ("../etc", "foo/bar", "..", "a\\b", "id with space"):
                with self.assertRaises(ValueError):
                    worker.handle("stems.status", {"track_id": bad_tid})

            # track.exportVideo rejects traversal style / invalid resolution even in fixture mode
            st = worker.handle("track.generate", {"prompt": "test", "duration": 2, "take_count": 1})
            deadline = time.monotonic() + 10.0
            while time.monotonic() < deadline:
                cur = worker.state()
                job = next((j for j in cur["jobs"] if j["id"] == st["jobs"][0]["id"]), None)
                if job and job["status"] == "complete":
                    track = job["result"]
                    break
                time.sleep(0.05)
            else:
                self.fail("fixture generate timed out")

            with self.assertRaises(ValueError):
                worker.handle(
                    "track.exportVideo",
                    {"track_id": track["id"], "style": "../../pwn", "resolution": "1280x720"},
                )
            with self.assertRaises(ValueError):
                worker.handle(
                    "track.exportVideo",
                    {"track_id": track["id"], "style": "waveform", "resolution": "640x480"},
                )
            # Ensure videos dir was not created by rejected calls
            self.assertFalse((self.root / "outputs" / "videos").exists())

            # stems.separate rejects malicious server-returned stem names (live mode)
            live_worker = StudioWorker(home_dir=self.root / "live", fixture_mode=False)
            try:
                wav = self.root / "live" / "outputs" / "tracks" / "t1.wav"
                _generate_fixture_wav(wav, duration=2.0)
                live_worker.tracks = [
                    {"id": "trk_safe1", "session_id": "sess_1", "audio_path": str(wav), "title": "T1"}
                ]
                with (
                    mock.patch.object(live_worker.manager, "start_stems", return_value={"status": "running"}),
                    mock.patch.object(
                        live_worker.manager,
                        "get_stems",
                        return_value={"status": "complete", "model": "htdemucs-6s", "stems": ["../escape"]},
                    ),
                ):
                    with self.assertRaises(ValueError):
                        live_worker.handle("stems.separate", {"track_id": "trk_safe1", "model": "htdemucs-6s"})
            finally:
                live_worker.shutdown()

            # cli._cmd_stems rejects malicious server-returned stem names
            from tape_deck.cli import _cmd_stems

            paths = ProjectPaths.discover(root=self.root / "cli_stems")
            paths.ensure_dirs()
            mgr = AceMusicManager(paths=paths)
            args = build_parser().parse_args(["stems", "sess_bad", "--model", "htdemucs-6s", "-o", str(self.root / "cli_out")])
            with (
                mock.patch.object(mgr, "start_stems", return_value={"status": "running"}),
                mock.patch.object(
                    mgr,
                    "get_stems",
                    return_value={"status": "complete", "model": "htdemucs-6s", "stems": ["../../evil"]},
                ),
            ):
                with self.assertRaisesRegex(AceMusicError, "Invalid stem name"):
                    _cmd_stems(mgr, args)
        finally:
            worker.shutdown()

    def test_p0_2_encode_upload_uses_frames_for_duration_and_seconds_for_elapsed(self) -> None:
        # Fixture mode matches real contract: encode.seconds is elapsed (0.1), duration = frames / 25.0
        fw = StudioWorker(home_dir=self.root / "fix_enc", fixture_mode=True)
        try:
            raw_wav = self.root / "demo3s.wav"
            _generate_fixture_wav(raw_wav, duration=3.0)
            res = fw.handle("track.encodeUpload", {"audio_path": str(raw_wav), "title": "Demo3s"})
            self.assertEqual(res["encode"]["seconds"], 0.1)
            self.assertEqual(res["encode"]["frames"], 75)
            self.assertEqual(res["track"]["duration"], 3.0)
            self.assertEqual(res["track"]["duration_seconds"], 3.0)
            self.assertEqual(res["track"]["elapsed_seconds"], 0.1)
        finally:
            fw.shutdown()

        # Live mode: frames=500 -> duration=20.0s, encode.seconds=1.35 -> elapsed_seconds=1.35
        lw = StudioWorker(home_dir=self.root / "live_enc", fixture_mode=False)
        try:
            raw_wav = self.root / "demo_live.wav"
            _generate_fixture_wav(raw_wav, duration=2.0)
            with (
                mock.patch.object(lw.manager, "upload_audio", return_value={"session_id": "sess_enc_live"}),
                mock.patch.object(lw.manager, "update_song_meta", return_value={"ok": True}),
                mock.patch.object(
                    lw.manager,
                    "encode_session",
                    return_value={"frames": 500, "seconds": 1.35},
                ),
            ):
                res = lw.handle("track.encodeUpload", {"audio_path": str(raw_wav), "title": "LiveEnc"})
            self.assertEqual(res["track"]["duration"], 20.0)
            self.assertEqual(res["track"]["duration_seconds"], 20.0)
            self.assertEqual(res["track"]["elapsed_seconds"], 1.35)
        finally:
            lw.shutdown()

    def test_p0_3_upgrade_service_lifecycle_lock_and_python_env_isolation(self) -> None:
        # build_env(include_detected_python=False) omits auto-detected venv Python
        paths = ProjectPaths.discover(root=self.root / "env_iso")
        paths.ensure_dirs()
        mgr = AceMusicManager(paths=paths)
        py_rel = Path("venv/Scripts/python.exe") if sys.platform == "win32" else Path("venv/bin/python")
        fake_py = paths.runtime_dir / "oldhash" / py_rel
        fake_py.parent.mkdir(parents=True, exist_ok=True)
        (paths.runtime_dir / "oldhash" / "ready").touch()
        fake_py.write_text("#!/bin/sh\n", encoding="utf-8")

        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ACEMUSIC_PYTHON", None)
            env_with = mgr.build_env(include_detected_python=True)
            env_without = mgr.build_env(include_detected_python=False)
            self.assertEqual(env_with.get("ACEMUSIC_PYTHON"), str(fake_py))
            self.assertNotIn("ACEMUSIC_PYTHON", env_without)

        # Explicit user ACEMUSIC_PYTHON is still honored even when include_detected_python=False
        with mock.patch.dict(os.environ, {"ACEMUSIC_PYTHON": "/custom/py"}, clear=False):
            env_explicit = mgr.build_env(include_detected_python=False)
            self.assertEqual(env_explicit.get("ACEMUSIC_PYTHON"), "/custom/py")

        # setup_runtime passes include_detected_python=False to run_native
        with mock.patch.object(mgr, "run_native", return_value=mock.Mock(returncode=0)) as mock_native:
            mgr.setup_runtime()
            self.assertFalse(mock_native.call_args.kwargs.get("include_detected_python", True))

        # Worker engine.upgrade stops running service before install_binary, restarts after, and guards concurrency
        lw = StudioWorker(home_dir=self.root / "live_upg", fixture_mode=False)
        try:
            call_order: list[str] = []
            lw.manager._owns_service = True
            with (
                mock.patch.object(lw.manager, "service_status", return_value={"running": True, "info": {"readiness": "ready"}}),
                mock.patch.object(lw.manager, "stop_service", side_effect=lambda: call_order.append("stop")),
                mock.patch.object(lw.manager, "install_binary", side_effect=lambda **kw: call_order.append("install_binary")),
                mock.patch.object(lw.manager, "setup_runtime", side_effect=lambda **kw: call_order.append("setup_runtime")),
                mock.patch.object(lw.manager, "invalidate_addons_cache", side_effect=lambda: call_order.append("invalidate")),
                mock.patch.object(lw.manager, "binary_version", return_value="0.4.1"),
                mock.patch.object(lw.manager, "start_service", side_effect=lambda **kw: call_order.append("start")),
                mock.patch.object(lw, "state", return_value={"ok": True}),
            ):
                res = lw.handle("engine.upgrade", {})
            self.assertEqual(res["version"], "0.4.1")
            self.assertEqual(call_order, ["stop", "install_binary", "setup_runtime", "invalidate", "start"])

            # Concurrent lock rejection
            self.assertTrue(lw._engine_op_lock.acquire(blocking=False))
            try:
                with self.assertRaisesRegex(AceMusicError, "already in progress"):
                    lw.handle("engine.upgrade", {})
                with self.assertRaisesRegex(AceMusicError, "already in progress"):
                    lw.handle("engine.installAudioEncoder", {})
            finally:
                lw._engine_op_lock.release()

            # engine.installAudioEncoder restarts managed service; reports restart_required for external
            ae_calls: list[str] = []
            lw.manager._owns_service = True
            with (
                mock.patch.object(lw.manager, "service_status", return_value={"running": True, "info": {"readiness": "ready"}}),
                mock.patch.object(lw.manager, "install_audio_encoder", side_effect=lambda **kw: ae_calls.append("install_ae") or {"hissyfilter_ready": True}),
                mock.patch.object(lw.manager, "stop_service", side_effect=lambda: ae_calls.append("stop")),
                mock.patch.object(lw.manager, "start_service", side_effect=lambda **kw: ae_calls.append("start")),
                mock.patch.object(lw, "state", return_value={"ok": True}),
            ):
                ae_res = lw.handle("engine.installAudioEncoder", {})
            self.assertFalse(ae_res["restart_required"])
            self.assertEqual(ae_calls, ["install_ae", "stop", "start"])

            lw.manager._owns_service = False
            with (
                mock.patch.object(lw.manager, "service_status", return_value={"running": True, "info": {"readiness": "ready"}}),
                mock.patch.object(lw.manager, "install_audio_encoder", return_value={"hissyfilter_ready": True}),
                mock.patch.object(lw.manager, "stop_service") as mock_stop,
                mock.patch.object(lw, "state", return_value={"ok": True}),
            ):
                ae_ext = lw.handle("engine.installAudioEncoder", {})
            self.assertTrue(ae_ext["restart_required"])
            mock_stop.assert_not_called()
        finally:
            lw.shutdown()

    def test_p1_7_24bit_wav_analysis_and_mixing_and_server_metrics(self) -> None:
        from tape_deck.worker import _analyze_wav_metrics, _mix_wav_stems_python

        def _write_24bit_wav(path: Path, amp_fraction: float) -> None:
            sr = 22050
            nframes = 2205
            raw = bytearray()
            sample_val = int(round(amp_fraction * 8388607))
            sample_bytes = sample_val.to_bytes(3, "little", signed=True)
            for _ in range(nframes * 2):
                raw.extend(sample_bytes)
            with wave.open(str(path), "wb") as wf:
                wf.setnchannels(2)
                wf.setsampwidth(3)
                wf.setframerate(sr)
                wf.writeframes(bytes(raw))

        wav24_a = self.root / "stem24_a.wav"
        wav24_b = self.root / "stem24_b.wav"
        _write_24bit_wav(wav24_a, 0.5)
        _write_24bit_wav(wav24_b, 0.25)

        dur, peak, rms = _analyze_wav_metrics(wav24_a)
        self.assertAlmostEqual(dur, 0.1, places=1)
        self.assertAlmostEqual(peak, 0.5, places=2)
        self.assertAlmostEqual(rms, 0.5, places=2)

        mixed_out = self.root / "mixed24.wav"
        mix_dur = _mix_wav_stems_python([(wav24_a, 0.5), (wav24_b, 0.5)], mixed_out)
        self.assertGreater(mix_dur, 0.0)
        self.assertTrue(mixed_out.is_file())
        _, m_peak, _ = _analyze_wav_metrics(mixed_out)
        self.assertAlmostEqual(m_peak, 0.375, places=2)

        # Unsupported 8-bit WAV raises ValueError instead of corrupting audio
        wav8 = self.root / "stem8.wav"
        with wave.open(str(wav8), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(1)
            wf.setframerate(22050)
            wf.writeframes(bytes([128] * 100))
        with self.assertRaisesRegex(ValueError, "Unsupported WAV sample width"):
            _mix_wav_stems_python([(wav8, 1.0)], self.root / "bad_mix.wav")

    def test_p1_8_stems_last_attempt_stale_cleanup_and_session_id_persistence(self) -> None:
        lw = StudioWorker(home_dir=self.root / "live_stems", fixture_mode=False)
        try:
            wav = self.root / "live_stems" / "outputs" / "tracks" / "song.wav"
            _generate_fixture_wav(wav, duration=2.0)
            lw.tracks = [{"id": "trk_abc", "session_id": "", "audio_path": str(wav), "title": "Song"}]
            lw._save_tracks()

            # Pre-populate a stale 6-stem file (piano.wav) to ensure 4-stem run removes it
            stems_dir = lw.manager.paths.outputs_dir / "stems" / "trk_abc"
            stems_dir.mkdir(parents=True, exist_ok=True)
            stale_piano = stems_dir / "piano.wav"
            _generate_fixture_wav(stale_piano, duration=1.0)

            def _fake_dl(sid: str, name: str, dest: Path, **kw: Any) -> Path:
                _generate_fixture_wav(dest, duration=1.0)
                return dest

            # 1. Server returns last_attempt failed alongside old stems -> must raise AceMusicError
            with (
                mock.patch.object(lw.manager, "upload_audio", return_value={"session_id": "sess_uploaded_1"}),
                mock.patch.object(lw.manager, "start_stems", return_value={"status": "running"}),
                mock.patch.object(
                    lw.manager,
                    "get_stems",
                    return_value={
                        "status": "complete",
                        "model": "htdemucs",
                        "stems": ["drums", "bass", "other", "vocals"],
                        "last_attempt": {"status": "failed", "error": "OOM on GPU"},
                    },
                ),
            ):
                with self.assertRaisesRegex(AceMusicError, "OOM on GPU"):
                    lw.handle("stems.separate", {"track_id": "trk_abc", "model": "htdemucs", "again": True})
            # Uploaded session_id was persisted onto the track!
            self.assertEqual(lw.tracks[0]["session_id"], "sess_uploaded_1")
            # Stale directory still intact because failed attempt aborted before swap
            self.assertTrue(stale_piano.is_file())

            # 2. Model mismatch rejected
            with (
                mock.patch.object(lw.manager, "start_stems", return_value={"status": "running"}),
                mock.patch.object(
                    lw.manager,
                    "get_stems",
                    return_value={
                        "status": "complete",
                        "model": "htdemucs-6s",
                        "stems": ["drums", "bass", "other", "vocals", "guitar", "piano"],
                    },
                ),
            ):
                with self.assertRaisesRegex(AceMusicError, "instead of requested"):
                    lw.handle("stems.separate", {"track_id": "trk_abc", "model": "htdemucs", "again": True})

            # 3. Successful 4-stem run preserves server peak/rms and removes stale piano.wav
            with (
                mock.patch.object(lw.manager, "start_stems", return_value={"status": "running"}),
                mock.patch.object(
                    lw.manager,
                    "get_stems",
                    return_value={
                        "status": "complete",
                        "model": "htdemucs",
                        "stems": [
                            {"name": "drums", "peak": 0.9123, "rms": 0.3456},
                            {"name": "bass", "peak": 0.8, "rms": 0.25},
                            {"name": "other", "peak": 0.7, "rms": 0.2},
                            {"name": "vocals", "peak": 0.85, "rms": 0.3},
                        ],
                    },
                ),
                mock.patch.object(lw.manager, "download_stem", side_effect=_fake_dl),
            ):
                sep = lw.handle("stems.separate", {"track_id": "trk_abc", "model": "htdemucs", "again": True})
            self.assertEqual([s["name"] for s in sep["stems"]], ["drums", "bass", "other", "vocals"])
            self.assertEqual(sep["stems"][0]["peak"], 0.9123)
            self.assertEqual(sep["stems"][0]["rms"], 0.3456)
            self.assertFalse(stale_piano.exists())

            # 4. stems.status passes timeout=5.0
            with mock.patch.object(lw.manager, "get_stems", return_value={"status": "complete"}) as mock_gs:
                lw.handle("stems.status", {"track_id": "trk_abc"})
                mock_gs.assert_called_once_with("sess_uploaded_1", auto_start=False, timeout=5.0)

            # 5. track.delete cleans up outputs/stems/<track_id>/
            self.assertTrue(stems_dir.is_dir())
            lw.handle("track.delete", {"id": "trk_abc"})
            self.assertFalse(stems_dir.exists())
        finally:
            lw.shutdown()

    def test_p1_10_cli_wraps_non_acemusic_errors(self) -> None:
        from tape_deck.cli import _cmd_export_mp4, _cmd_rerender, _cmd_stems, _read_optional_lyrics

        paths = ProjectPaths.discover(root=self.root / "cli_wrap")
        paths.ensure_dirs()
        mgr = AceMusicManager(paths=paths)

        # Missing lyrics file -> AceMusicError
        ns_lyr = argparse.Namespace(lyrics_file=str(self.root / "no_such_lyrics.txt"), lyrics=None)
        with self.assertRaises(AceMusicError):
            _read_optional_lyrics(ns_lyr)

        # rerender --strength 0.0 -> AceMusicError
        ns_rr = build_parser().parse_args(["rerender", "sess_1", "--strength", "0.0"])
        with self.assertRaises(AceMusicError):
            _cmd_rerender(mgr, ns_rr)

        # export-mp4 RuntimeError (e.g. missing ffmpeg) -> AceMusicError
        wav = self.root / "cli_wrap" / "tone.wav"
        _generate_fixture_wav(wav, duration=1.0)
        ns_mp4 = build_parser().parse_args(["export-mp4", str(wav), "-o", str(self.root / "cli_wrap" / "out.mp4")])
        with mock.patch("tape_deck.video_export.shutil.which", return_value=None):
            with self.assertRaises(AceMusicError):
                _cmd_export_mp4(mgr, ns_mp4)

        # stems --install failure -> AceMusicError
        ns_st = build_parser().parse_args(["stems", "--install", "--model", "htdemucs"])
        with mock.patch("tape_deck.stems.install_stem_model", side_effect=RuntimeError("boom")):
            with self.assertRaisesRegex(AceMusicError, "boom"):
                _cmd_stems(mgr, ns_st)

    def test_p1_11_segmented_supports_ogg(self) -> None:
        import array
        import subprocess
        from tape_deck.segmented import _encode_audio_stereo_f32

        samples = array.array("f", [0.1, -0.1] * 200)
        seen_cmds: list[list[str]] = []

        def fake_run(cmd: list[str], **kw: Any) -> subprocess.CompletedProcess[bytes]:
            seen_cmds.append(list(cmd))
            Path(cmd[-1]).write_bytes(FAKE_OGG_BYTES)
            return subprocess.CompletedProcess(cmd, 0, stdout=b"", stderr=b"")

        out = self.root / "stitched.ogg"
        with (
            mock.patch("tape_deck.segmented.shutil.which", return_value="/usr/bin/ffmpeg"),
            mock.patch("tape_deck.segmented.subprocess.run", side_effect=fake_run),
        ):
            res = _encode_audio_stereo_f32(samples, out, sample_rate=44100, audio_format="ogg")
        self.assertEqual(res, out.resolve())
        self.assertTrue(out.is_file())
        self.assertIn("libvorbis", seen_cmds[0])

    def test_p1_12_detect_runtime_python_uses_ready_file_and_lstat(self) -> None:
        paths = ProjectPaths.discover(root=self.root / "rt_symlink")
        paths.ensure_dirs()
        mgr = AceMusicManager(paths=paths)
        shared_py = self.root / "base_python"
        shared_py.write_text("#!/bin/sh\n", encoding="utf-8")
        os.utime(shared_py, (1_700_000_000.0, 1_700_000_000.0))

        py_rel = Path("venv/Scripts/python.exe") if sys.platform == "win32" else Path("venv/bin/python")
        old_dir = paths.runtime_dir / "aaaa_old"
        new_dir = paths.runtime_dir / "zzzz_new"
        old_py = old_dir / py_rel
        new_py = new_dir / py_rel
        old_py.parent.mkdir(parents=True, exist_ok=True)
        new_py.parent.mkdir(parents=True, exist_ok=True)
        old_py.symlink_to(shared_py)
        new_py.symlink_to(shared_py)
        (old_dir / "ready").write_text("ok", encoding="utf-8")
        (new_dir / "ready").write_text("ok", encoding="utf-8")
        os.utime(old_dir / "ready", (1_700_000_100.0, 1_700_000_100.0))
        os.utime(new_dir / "ready", (1_800_000_200.0, 1_800_000_200.0))

        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ACEMUSIC_PYTHON", None)
            with mock.patch.object(mgr, "binary_version", return_value=None):
                picked = mgr.detect_runtime_python()
        self.assertEqual(picked, new_py)

    def test_p1_13_build_env_sets_acemusic_audiocpp_server(self) -> None:
        paths = ProjectPaths.discover(root=self.root / "env_audiocpp")
        paths.ensure_dirs()
        mgr = AceMusicManager(paths=paths)
        fake_engine = self.root / "audiocpp_server"
        fake_engine.write_bytes(b"#!/bin/sh\n")
        with (
            mock.patch.dict(os.environ, {}, clear=False),
            mock.patch("tape_deck.stems._resolve_engine_path", return_value=fake_engine),
        ):
            os.environ.pop("ACEMUSIC_AUDIOCPP_SERVER", None)
            env = mgr.build_env()
        self.assertEqual(env.get("ACEMUSIC_AUDIOCPP_SERVER"), str(fake_engine))

    def test_p1_14_save_mix_volume_validation_and_no_value_error_swallow(self) -> None:
        fw = StudioWorker(home_dir=self.root / "fix_mix", fixture_mode=True)
        try:
            st = fw.handle("track.generate", {"prompt": "test", "duration": 2, "take_count": 1})
            deadline = time.monotonic() + 10.0
            while time.monotonic() < deadline:
                cur = fw.state()
                job = next((j for j in cur["jobs"] if j["id"] == st["jobs"][0]["id"]), None)
                if job and job["status"] == "complete":
                    track = job["result"]
                    break
                time.sleep(0.05)
            else:
                self.fail("fixture generate timed out")

            fw.handle("stems.separate", {"track_id": track["id"], "model": "htdemucs"})

            # NaN, Inf, negative, > 2.0 rejected
            for bad_vol in (float("nan"), float("inf"), -0.1, 2.5):
                with self.assertRaises(ValueError):
                    fw.handle(
                        "stems.saveMix",
                        {"track_id": track["id"], "tracks": [{"name": "drums", "volume": bad_vol}]},
                    )

            # All stems muted raises ValueError (NOT silently swallowed in fixture mode!)
            with self.assertRaises(ValueError):
                fw.handle(
                    "stems.saveMix",
                    {
                        "track_id": track["id"],
                        "tracks": [
                            {"name": "drums", "volume": 0.0},
                            {"name": "bass", "volume": 0.0},
                        ],
                    },
                )
        finally:
            fw.shutdown()

    def test_p2_16_detect_addons_status_cache_and_invalidation(self) -> None:
        paths = ProjectPaths.discover(root=self.root / "addons_cache")
        paths.ensure_dirs()
        mgr = AceMusicManager(paths=paths)
        with (
            mock.patch.object(mgr, "binary_version", return_value="0.4.1"),
            mock.patch("tape_deck.stems.get_stems_install_status", return_value={"engine_installed": False, "installed_models": [], "catalog": []}) as mock_st,
        ):
            r1 = mgr.detect_addons_status()
            r2 = mgr.detect_addons_status()
            self.assertEqual(r1, r2)
            # Second call within TTL hits cache without re-invoking get_stems_install_status
            self.assertEqual(mock_st.call_count, 1)

            mgr.invalidate_addons_cache()
            mgr.detect_addons_status()
            self.assertEqual(mock_st.call_count, 2)


if __name__ == "__main__":
    unittest.main()
