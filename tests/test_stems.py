"""Unit tests for tape_deck.stems."""

from __future__ import annotations

import array
import gzip
import hashlib
import io
import json
import math
import os
import shutil
import stat
import tempfile
import unittest
import urllib.error
import wave
from pathlib import Path
from unittest import mock

from tape_deck import stems
from tape_deck.client import is_windows


def _write_stereo_wav(path: Path, freq_hz: float, duration_seconds: float = 1.0) -> Path:
    sample_rate = 48000
    n_frames = int(round(duration_seconds * sample_rate))
    samples = array.array("h")
    amp = 0.25 * 32767.0
    step = 2.0 * math.pi * freq_hz / sample_rate
    for i in range(n_frames):
        val = int(amp * math.sin(step * i))
        samples.append(val)
        samples.append(val)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(samples.tobytes())
    return path


class _FakeHTTPResponse:
    def __init__(self, payload: bytes) -> None:
        self._buf = io.BytesIO(payload)

    def read(self, size: int = -1) -> bytes:
        return self._buf.read(size)

    def __enter__(self) -> "_FakeHTTPResponse":
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self._buf.close()


class StemsStatusAndInstallTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory(prefix="td-stems-")
        self.tmp = Path(self._tmpdir.name)
        self.fake_home = self.tmp / "home"
        self.fake_home.mkdir()
        self.models_dir = self.tmp / "models"
        self.models_dir.mkdir()

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_constants_and_canonical_engine_path(self) -> None:
        self.assertEqual(stems.AUDIOCPP_PIN, "b677fc9b7517")
        self.assertEqual(
            set(stems.AUDIOCPP_SERVER_ASSETS.keys()),
            {"linux-x64", "windows-x64", "darwin-arm64"},
        )
        self.assertEqual(set(stems.STEM_MODELS.keys()), {"htdemucs", "htdemucs-6s"})
        self.assertEqual(
            stems.STEM_MODELS["htdemucs"]["stems"],
            ["drums", "bass", "other", "vocals"],
        )
        self.assertEqual(
            stems.STEM_MODELS["htdemucs-6s"]["stems"],
            ["drums", "bass", "other", "vocals", "guitar", "piano"],
        )

        with (
            mock.patch.object(Path, "home", return_value=self.fake_home),
            mock.patch.dict(os.environ, {}, clear=False),
        ):
            os.environ.pop("XDG_DATA_HOME", None)
            p = stems.audiocpp_server_path()
        expected_bin = "audiocpp_server.exe" if is_windows() else "audiocpp_server"
        self.assertEqual(
            p,
            self.fake_home
            / ".local"
            / "share"
            / "acemusic"
            / "audiocpp"
            / "b677fc9b7517"
            / expected_bin,
        )

    def test_audiocpp_server_path_respects_xdg_data_home_on_linux(self) -> None:
        custom_xdg = self.tmp / "custom_xdg_data"
        with (
            mock.patch.object(stems, "is_windows", return_value=False),
            mock.patch("tape_deck.stems.platform.system", return_value="Linux"),
            mock.patch.dict(os.environ, {"XDG_DATA_HOME": str(custom_xdg)}, clear=False),
        ):
            p = stems.audiocpp_server_path()
        self.assertEqual(
            p,
            custom_xdg / "acemusic" / "audiocpp" / stems.AUDIOCPP_PIN / "audiocpp_server",
        )

    def test_get_stems_install_status_empty_and_partial(self) -> None:
        with (
            mock.patch.object(Path, "home", return_value=self.fake_home),
            mock.patch.dict(os.environ, {}, clear=False),
        ):
            os.environ.pop("ACEMUSIC_AUDIOCPP_SERVER", None)
            status = stems.get_stems_install_status(self.models_dir)

        self.assertFalse(status["engine_installed"])
        self.assertIsNone(status["engine_path"])
        self.assertEqual(status["installed_models"], [])
        self.assertEqual(len(status["catalog"]), 2)
        by_id = {entry["id"]: entry for entry in status["catalog"]}
        self.assertFalse(by_id["htdemucs"]["installed"])
        self.assertFalse(by_id["htdemucs-6s"]["installed"])
        self.assertEqual(by_id["htdemucs"]["family"], "htdemucs")
        self.assertEqual(by_id["htdemucs-6s"]["family"], "htdemucs_6stems")
        self.assertEqual(by_id["htdemucs"]["license"], "MIT (Meta Demucs)")

        # Recipe without referenced .gguf must NOT report installed
        audio_cpp = self.models_dir / "audio.cpp"
        audio_cpp.mkdir(parents=True)
        (audio_cpp / "htdemucs.json").write_text(
            json.dumps({"family": "htdemucs", "path": "htdemucs-q8_0.gguf"}),
            encoding="utf-8",
        )
        with mock.patch.object(Path, "home", return_value=self.fake_home):
            status2 = stems.get_stems_install_status(self.models_dir)
        self.assertEqual(status2["installed_models"], [])

        # Adding .gguf + env override for engine marks both installed
        (audio_cpp / "htdemucs-q8_0.gguf").write_bytes(b"GGUF-DATA")
        custom_engine = self.tmp / "custom_audiocpp_server"
        custom_engine.write_bytes(b"#!/bin/sh\n")
        with (
            mock.patch.object(Path, "home", return_value=self.fake_home),
            mock.patch.dict(os.environ, {"ACEMUSIC_AUDIOCPP_SERVER": str(custom_engine)}),
        ):
            status3 = stems.get_stems_install_status(self.models_dir)
        self.assertTrue(status3["engine_installed"])
        self.assertEqual(status3["engine_path"], str(custom_engine))
        self.assertEqual(status3["installed_models"], ["htdemucs"])

    def test_install_stem_model_unknown_id_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            stems.install_stem_model(self.models_dir, "nonexistent-model")

    def test_install_stem_model_success_verifies_sha256_and_schemas(self) -> None:
        fake_binary = b"\x7fELF-fake-audiocpp-server"
        fake_binary_sha = hashlib.sha256(fake_binary).hexdigest()
        fake_gz = gzip.compress(fake_binary)
        fake_gguf = b"GGUF-HTDEMUCS-6S-WEIGHTS-0123456789"
        fake_sha = hashlib.sha256(fake_gguf).hexdigest()

        patched_models = {
            k: dict(v) for k, v in stems.STEM_MODELS.items()
        }
        patched_models["htdemucs-6s"]["sha256"] = fake_sha
        patched_engine_sha = {**stems.AUDIOCPP_SERVER_SHA256, "linux-x64": fake_binary_sha}

        requested_urls: list[str] = []

        def fake_urlopen(req: object, timeout: float = 300.0) -> _FakeHTTPResponse:
            url = req.full_url if hasattr(req, "full_url") else str(req)
            requested_urls.append(url)
            if url.endswith(".gz"):
                return _FakeHTTPResponse(fake_gz)
            if url.endswith(".gguf"):
                return _FakeHTTPResponse(fake_gguf)
            raise AssertionError(f"Unexpected URL requested: {url}")

        progress_msgs: list[str] = []
        with (
            mock.patch.object(Path, "home", return_value=self.fake_home),
            mock.patch.dict(os.environ, {}, clear=False),
            mock.patch.object(stems, "STEM_MODELS", patched_models),
            mock.patch.object(stems, "AUDIOCPP_SERVER_SHA256", patched_engine_sha),
            mock.patch.object(stems, "_current_platform_key", return_value="linux-x64"),
            mock.patch.object(stems, "_audiocpp_backend", return_value="cpu"),
            mock.patch("tape_deck.stems.urllib.request.urlopen", side_effect=fake_urlopen),
        ):
            os.environ.pop("ACEMUSIC_AUDIOCPP_SERVER", None)
            os.environ.pop("XDG_DATA_HOME", None)
            result = stems.install_stem_model(
                self.models_dir,
                "htdemucs-6s",
                source="huggingface",
                progress_cb=progress_msgs.append,
            )

        self.assertTrue(result["engine_installed"])
        self.assertEqual(result["installed_models"], ["htdemucs-6s"])
        self.assertGreaterEqual(len(progress_msgs), 2)
        self.assertEqual(len(requested_urls), 2)

        # Verify audiocpp_server binary and build.json schema
        engine_path = Path(result["engine_path"])
        self.assertTrue(engine_path.is_file())
        self.assertEqual(engine_path.read_bytes(), fake_binary)
        if not is_windows():
            mode = stat.S_IMODE(engine_path.stat().st_mode)
            self.assertEqual(mode, 0o755)

        build_json_path = engine_path.parent / "build.json"
        self.assertTrue(build_json_path.is_file())
        build_data = json.loads(build_json_path.read_text(encoding="utf-8"))
        self.assertEqual(
            build_data,
            {
                "backend": "cpu",
                "families": "htdemucs,htdemucs_6stems",
            },
        )

        # Verify GGUF file and recipe JSON schema
        audio_cpp = self.models_dir / "audio.cpp"
        gguf_path = audio_cpp / "htdemucs-6stems-q8_0.gguf"
        recipe_path = audio_cpp / "htdemucs-6s.json"
        self.assertEqual(gguf_path.read_bytes(), fake_gguf)
        recipe = json.loads(recipe_path.read_text(encoding="utf-8"))
        self.assertEqual(
            recipe,
            {
                "family": "htdemucs_6stems",
                "kind": "sep",
                "backend": "cpu",
                "path": "htdemucs-6stems-q8_0.gguf",
                "license": "MIT (Meta Demucs)",
            },
        )

        # Ensure no leftover temp files
        self.assertEqual(list(audio_cpp.glob("*.tmp")), [])
        self.assertEqual(list(engine_path.parent.glob("*.tmp")), [])

    def test_install_stem_model_sha256_mismatch_rejects_and_cleans_temp(self) -> None:
        fake_binary = b"server-bin"
        fake_gz = gzip.compress(fake_binary)
        patched_engine_sha = {
            **stems.AUDIOCPP_SERVER_SHA256,
            "linux-x64": hashlib.sha256(fake_binary).hexdigest(),
        }

        def fake_urlopen(req: object, timeout: float = 300.0) -> _FakeHTTPResponse:
            url = req.full_url if hasattr(req, "full_url") else str(req)
            if url.endswith(".gz"):
                return _FakeHTTPResponse(fake_gz)
            return _FakeHTTPResponse(b"corrupted-gguf-payload")

        with (
            mock.patch.object(Path, "home", return_value=self.fake_home),
            mock.patch.dict(os.environ, {}, clear=False),
            mock.patch.object(stems, "AUDIOCPP_SERVER_SHA256", patched_engine_sha),
            mock.patch.object(stems, "_current_platform_key", return_value="linux-x64"),
            mock.patch("tape_deck.stems.urllib.request.urlopen", side_effect=fake_urlopen),
        ):
            os.environ.pop("ACEMUSIC_AUDIOCPP_SERVER", None)
            os.environ.pop("XDG_DATA_HOME", None)
            with self.assertRaisesRegex(RuntimeError, "SHA-256 mismatch"):
                stems.install_stem_model(self.models_dir, "htdemucs")

        audio_cpp = self.models_dir / "audio.cpp"
        self.assertFalse((audio_cpp / "htdemucs-q8_0.gguf").exists())
        self.assertFalse((audio_cpp / "htdemucs.json").exists())
        self.assertEqual(list(audio_cpp.glob("*.tmp")), [])

    def test_audiocpp_server_sha256_mismatch_rejects_and_cleans_temp(self) -> None:
        tampered_gz = gzip.compress(b"tampered-server-binary")

        with (
            mock.patch.object(Path, "home", return_value=self.fake_home),
            mock.patch.dict(os.environ, {}, clear=False),
            mock.patch.object(stems, "_current_platform_key", return_value="linux-x64"),
            mock.patch(
                "tape_deck.stems.urllib.request.urlopen",
                return_value=_FakeHTTPResponse(tampered_gz),
            ),
        ):
            os.environ.pop("ACEMUSIC_AUDIOCPP_SERVER", None)
            os.environ.pop("XDG_DATA_HOME", None)
            dest = stems.audiocpp_server_path()
            with self.assertRaisesRegex(RuntimeError, "SHA-256 mismatch for audiocpp_server"):
                stems._ensure_audiocpp_server()

        self.assertFalse(dest.exists())
        self.assertEqual(list(dest.parent.glob("*.tmp")), [])

    def test_audiocpp_server_gzip_bomb_rejected_and_cleans_temp(self) -> None:
        oversized_payload = b"A" * 4096
        oversized_gz = gzip.compress(oversized_payload)
        patched_sha = {
            **stems.AUDIOCPP_SERVER_SHA256,
            "linux-x64": hashlib.sha256(oversized_payload).hexdigest(),
        }

        with (
            mock.patch.object(Path, "home", return_value=self.fake_home),
            mock.patch.dict(os.environ, {}, clear=False),
            mock.patch.object(stems, "MAX_AUDIOCPP_BINARY_BYTES", 1024),
            mock.patch.object(stems, "AUDIOCPP_SERVER_SHA256", patched_sha),
            mock.patch.object(stems, "_current_platform_key", return_value="linux-x64"),
            mock.patch(
                "tape_deck.stems.urllib.request.urlopen",
                return_value=_FakeHTTPResponse(oversized_gz),
            ),
        ):
            os.environ.pop("ACEMUSIC_AUDIOCPP_SERVER", None)
            os.environ.pop("XDG_DATA_HOME", None)
            dest = stems.audiocpp_server_path()
            with self.assertRaisesRegex(RuntimeError, "exceeds maximum allowed size"):
                stems._ensure_audiocpp_server()

        self.assertFalse(dest.exists())
        self.assertEqual(list(dest.parent.glob("*.tmp")), [])

    def test_install_stem_model_mirror_selection_and_fallback(self) -> None:
        fake_binary = b"server-bin"
        fake_gz = gzip.compress(fake_binary)
        fake_gguf = b"GGUF-MIRROR-OK"
        fake_sha = hashlib.sha256(fake_gguf).hexdigest()

        patched_models = {k: dict(v) for k, v in stems.STEM_MODELS.items()}
        patched_models["htdemucs"]["sha256"] = fake_sha
        patched_engine_sha = {
            **stems.AUDIOCPP_SERVER_SHA256,
            "linux-x64": hashlib.sha256(fake_binary).hexdigest(),
        }

        seen_urls: list[str] = []

        def fake_urlopen_fallback(req: object, timeout: float = 300.0) -> _FakeHTTPResponse:
            url = req.full_url if hasattr(req, "full_url") else str(req)
            seen_urls.append(url)
            if url.endswith(".gz"):
                return _FakeHTTPResponse(fake_gz)
            if url.startswith("https://huggingface.co/"):
                raise urllib.error.URLError("primary unreachable")
            return _FakeHTTPResponse(fake_gguf)

        with (
            mock.patch.object(Path, "home", return_value=self.fake_home),
            mock.patch.dict(os.environ, {}, clear=False),
            mock.patch.object(stems, "STEM_MODELS", patched_models),
            mock.patch.object(stems, "AUDIOCPP_SERVER_SHA256", patched_engine_sha),
            mock.patch.object(stems, "_current_platform_key", return_value="linux-x64"),
            mock.patch("tape_deck.stems.urllib.request.urlopen", side_effect=fake_urlopen_fallback),
        ):
            os.environ.pop("ACEMUSIC_AUDIOCPP_SERVER", None)
            os.environ.pop("XDG_DATA_HOME", None)
            status = stems.install_stem_model(self.models_dir, "htdemucs", source="huggingface")

        self.assertEqual(status["installed_models"], ["htdemucs"])
        gguf_urls = [u for u in seen_urls if u.endswith(".gguf")]
        self.assertEqual(len(gguf_urls), 2)
        self.assertTrue(gguf_urls[0].startswith("https://huggingface.co/"))
        self.assertTrue(gguf_urls[1].startswith("https://hf-mirror.com/"))

        # ModelScope source prefers hf-mirror.com first
        mirror_urls = stems._candidate_model_urls(
            stems.STEM_MODELS["htdemucs"]["url"], "modelscope"
        )
        self.assertTrue(mirror_urls[0].startswith("https://hf-mirror.com/"))
        self.assertTrue(mirror_urls[1].startswith("https://huggingface.co/"))


class MixStemsValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory(prefix="td-mix-val-")
        self.tmp = Path(self._tmpdir.name)
        self.stem_a = _write_stereo_wav(self.tmp / "drums.wav", 220.0, duration_seconds=0.5)

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_invalid_format_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            stems.mix_stems_ffmpeg([(self.stem_a, 1.0)], self.tmp / "out.aac", audio_format="aac")

    def test_all_muted_raises_value_error(self) -> None:
        with mock.patch("tape_deck.stems.shutil.which", return_value="/usr/bin/ffmpeg"):
            with self.assertRaises(ValueError):
                stems.mix_stems_ffmpeg([(self.stem_a, 0.0), (self.stem_a, 0.001)], self.tmp / "out.wav", audio_format="wav")

    def test_negative_or_out_of_range_volume_raises_value_error(self) -> None:
        with mock.patch("tape_deck.stems.shutil.which", return_value="/usr/bin/ffmpeg"):
            for bad_vol in (-0.5, 2.5, float("nan"), float("inf")):
                with self.assertRaises(ValueError):
                    stems.mix_stems_ffmpeg([(self.stem_a, bad_vol)], self.tmp / "out.wav", audio_format="wav")

    def test_missing_active_stem_raises_file_not_found(self) -> None:
        with mock.patch("tape_deck.stems.shutil.which", return_value="/usr/bin/ffmpeg"):
            with self.assertRaises(FileNotFoundError):
                stems.mix_stems_ffmpeg([(self.tmp / "missing.wav", 1.0)], self.tmp / "out.wav", audio_format="wav")

    def test_missing_ffmpeg_raises_runtime_error(self) -> None:
        with mock.patch("tape_deck.stems.shutil.which", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "ffmpeg"):
                stems.mix_stems_ffmpeg([(self.stem_a, 1.0)], self.tmp / "out.mp3", audio_format="mp3")


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not available on PATH")
class MixStemsFFmpegIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory(prefix="td-mix-int-")
        self.tmp = Path(self._tmpdir.name)
        self.drums = _write_stereo_wav(self.tmp / "drums.wav", 160.0, duration_seconds=1.0)
        self.bass = _write_stereo_wav(self.tmp / "bass.wav", 110.0, duration_seconds=1.0)
        self.vocals = _write_stereo_wav(self.tmp / "vocals.wav", 440.0, duration_seconds=1.0)

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_mix_solo_wav(self) -> None:
        out = self.tmp / "solo.wav"
        returned = stems.mix_stems_ffmpeg([(self.vocals, 0.85)], out, audio_format="wav")
        self.assertEqual(returned, out)
        self.assertTrue(out.is_file())
        self.assertGreater(out.stat().st_size, 1024)
        with wave.open(str(out), "rb") as wf:
            self.assertEqual(wf.getnchannels(), 2)
            self.assertGreater(wf.getnframes(), 40000)

    def test_mix_multi_stem_skips_muted_to_mp3(self) -> None:
        out = self.tmp / "mix.mp3"
        # Include a muted stem pointing to a non-existent path to prove muted stems are skipped
        returned = stems.mix_stems_ffmpeg(
            [
                (self.drums, 1.1),
                (self.bass, 0.9),
                (self.tmp / "muted_not_read.wav", 0.0),
                (self.vocals, 0.0005),
            ],
            out,
            audio_format="mp3",
        )
        self.assertEqual(returned, out)
        self.assertTrue(out.is_file())
        self.assertGreater(out.stat().st_size, 2048)
        self.assertEqual(list(self.tmp.glob("*.tmp.mp3")), [])

    def test_mix_multi_stem_ogg_and_flac(self) -> None:
        out_ogg = self.tmp / "mix.ogg"
        stems.mix_stems_ffmpeg(
            [(self.drums, 1.0), (self.bass, 1.0), (self.vocals, 0.7)],
            out_ogg,
            audio_format="ogg",
        )
        self.assertTrue(out_ogg.is_file())
        self.assertGreater(out_ogg.stat().st_size, 1024)

        out_flac = self.tmp / "mix.flac"
        stems.mix_stems_ffmpeg(
            [(self.drums, 1.0), (self.vocals, 1.2)],
            out_flac,
            audio_format="flac",
        )
        self.assertTrue(out_flac.is_file())
        self.assertGreater(out_flac.stat().st_size, 1024)


if __name__ == "__main__":
    unittest.main()
