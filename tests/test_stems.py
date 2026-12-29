"""Unit tests for tape_deck.stems."""

from __future__ import annotations

import array
import json
import math
import os
import shutil
import tempfile
import unittest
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
