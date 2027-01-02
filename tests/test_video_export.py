"""Unit tests for tape_deck.video_export."""

from __future__ import annotations

import array
import math
import shutil
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

from tape_deck.video_export import export_track_mp4


def _write_synthetic_stereo_wav(
    path: Path,
    *,
    duration_seconds: float = 2.0,
    sample_rate: int = 48000,
    left_hz: float = 440.0,
    right_hz: float = 660.0,
) -> Path:
    n_frames = int(round(duration_seconds * sample_rate))
    samples = array.array("h")
    amp = 0.35 * 32767.0
    two_pi_l = 2.0 * math.pi * left_hz / sample_rate
    two_pi_r = 2.0 * math.pi * right_hz / sample_rate
    for i in range(n_frames):
        samples.append(int(amp * math.sin(two_pi_l * i)))
        samples.append(int(amp * math.sin(two_pi_r * i)))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(samples.tobytes())
    return path


class VideoExportValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory(prefix="td-vid-val-")
        self.tmp = Path(self._tmpdir.name)
        self.wav = _write_synthetic_stereo_wav(self.tmp / "tone.wav", duration_seconds=0.5)

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_missing_audio_raises_file_not_found(self) -> None:
        with self.assertRaises(FileNotFoundError):
            export_track_mp4(self.tmp / "does_not_exist.wav", self.tmp / "out.mp4")

    def test_invalid_style_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            export_track_mp4(self.wav, self.tmp / "out.mp4", style="kaleidoscope")

    def test_invalid_resolution_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            export_track_mp4(self.wav, self.tmp / "out.mp4", resolution="640x480")

    def test_output_path_is_directory_raises_value_error(self) -> None:
        out_dir = self.tmp / "already_a_dir"
        out_dir.mkdir()
        with self.assertRaises(ValueError):
            export_track_mp4(self.wav, out_dir, style="black")

    def test_source_path_is_resolved(self) -> None:
        rel_dir = self.tmp / "sub"
        rel_dir.mkdir()
        unnormalized_src = rel_dir / ".." / "tone.wav"
        seen_cmds: list[list[str]] = []

        def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
            if "-encoders" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=b" V....D libx264 ", stderr=b"")
            seen_cmds.append(list(cmd))
            Path(cmd[-1]).write_bytes(b"\x00" * 1024)
            return subprocess.CompletedProcess(cmd, 0, stdout=b"", stderr=b"")

        out = self.tmp / "resolved.mp4"
        with (
            mock.patch("tape_deck.video_export.shutil.which", side_effect=lambda name: f"/usr/bin/{name}" if name == "ffmpeg" else None),
            mock.patch("tape_deck.video_export.subprocess.run", side_effect=fake_run),
        ):
            export_track_mp4(unnormalized_src, out, style="black")
        self.assertIn(str(self.wav.resolve()), seen_cmds[0])

    def test_missing_ffmpeg_raises_runtime_error(self) -> None:
        with mock.patch("tape_deck.video_export.shutil.which", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "ffmpeg"):
                export_track_mp4(self.wav, self.tmp / "out.mp4", style="black")

    def test_encodes_with_openh264_when_ffmpeg_has_no_x264(self) -> None:
        for encoders, codec in ((b" V....D libx264              H.264\n", "libx264"), (b" V....D libopenh264          OpenH264\n", "libopenh264")):
            cmds: list[list[str]] = []

            def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
                if "-encoders" in cmd:
                    return subprocess.CompletedProcess(cmd, 0, stdout=encoders, stderr=b"")
                cmds.append(list(cmd))
                Path(cmd[-1]).write_bytes(b"\x00" * 1024)
                return subprocess.CompletedProcess(cmd, 0, stdout=b"", stderr=b"")

            with (
                self.subTest(codec),
                mock.patch("tape_deck.video_export.shutil.which", side_effect=lambda name: name if name == "ffmpeg" else None),
                mock.patch("tape_deck.video_export.subprocess.run", side_effect=fake_run),
            ):
                export_track_mp4(self.wav, self.tmp / f"{codec}.mp4", style="black")
                self.assertEqual(cmds[0][cmds[0].index("-c:v") + 1], codec)
                # OpenH264 stops at options of x264.
                self.assertEqual("-crf" in cmds[0], codec == "libx264")
                self.assertEqual("-tune" in cmds[0], codec == "libx264")

    def test_spectrum_falls_back_to_showwaves_when_showfreqs_missing(self) -> None:
        seen_cmds: list[list[str]] = []

        def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
            if "-encoders" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=b" V....D libx264 ", stderr=b"")
            seen_cmds.append(list(cmd))
            if len(seen_cmds) == 1:
                return subprocess.CompletedProcess(
                    cmd,
                    1,
                    stdout=b"",
                    stderr=b"No such filter: 'showfreqs'\nError initializing complex filters.",
                )
            Path(cmd[-1]).write_bytes(b"\x00" * 4096)
            return subprocess.CompletedProcess(cmd, 0, stdout=b"", stderr=b"")

        out = self.tmp / "fallback.mp4"
        with (
            mock.patch("tape_deck.video_export.shutil.which", side_effect=lambda name: f"/usr/bin/{name}" if name == "ffmpeg" else None),
            mock.patch("tape_deck.video_export.subprocess.run", side_effect=fake_run),
        ):
            res = export_track_mp4(self.wav, out, style="spectrum", resolution="1280x720")

        self.assertEqual(len(seen_cmds), 2)
        self.assertIn("showfreqs=", " ".join(seen_cmds[0]))
        self.assertIn("showwaves=", " ".join(seen_cmds[1]))
        self.assertTrue(out.is_file())
        self.assertEqual(res["video_path"], str(out))
        self.assertEqual(res["style"], "spectrum")
        self.assertEqual(res["resolution"], "1280x720")
        self.assertAlmostEqual(res["duration_seconds"], 0.5, places=1)
        self.assertEqual(res["size_bytes"], 4096)
        self.assertEqual(list(self.tmp.glob("*.tmp.mp4")), [])

    def test_atomic_cleanup_on_ffmpeg_failure(self) -> None:
        out = self.tmp / "broken.mp4"

        def fail_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
            if "-encoders" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=b" V....D libx264 ", stderr=b"")
            Path(cmd[-1]).write_bytes(b"partial-data")
            return subprocess.CompletedProcess(cmd, 1, stdout=b"", stderr=b"encode error")

        with (
            mock.patch("tape_deck.video_export.shutil.which", side_effect=lambda name: f"/usr/bin/{name}" if name == "ffmpeg" else None),
            mock.patch("tape_deck.video_export.subprocess.run", side_effect=fail_run),
        ):
            with self.assertRaisesRegex(RuntimeError, "encode error"):
                export_track_mp4(self.wav, out, style="waveform")

        self.assertFalse(out.exists())
        self.assertEqual(list(self.tmp.glob("*.tmp.mp4")), [])


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not available on PATH")
class VideoExportFFmpegIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory(prefix="td-vid-int-")
        self.tmp = Path(self._tmpdir.name)
        self.wav = _write_synthetic_stereo_wav(self.tmp / "track.wav", duration_seconds=2.0)

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_export_black_mode(self) -> None:
        out = self.tmp / "nested" / "black.mp4"
        res = export_track_mp4(self.wav, out, style="black", resolution="1280x720")
        self.assertTrue(out.is_file())
        self.assertGreater(res["size_bytes"], 2048)
        self.assertEqual(res["video_path"], str(out))
        self.assertEqual(res["style"], "black")
        self.assertEqual(res["resolution"], "1280x720")
        self.assertGreaterEqual(res["duration_seconds"], 1.9)
        self.assertLessEqual(res["duration_seconds"], 2.2)
        self.assertEqual(list(out.parent.glob("*.tmp.mp4")), [])

    def test_export_waveform_mode(self) -> None:
        out = self.tmp / "waveform.mp4"
        res = export_track_mp4(
            self.wav,
            out,
            style="waveform",
            resolution="1280x720",
            title="Tape Deck Test",
            subtitle="SG-03 Studio",
        )
        self.assertTrue(out.is_file())
        self.assertGreater(res["size_bytes"], 2048)
        self.assertEqual(res["style"], "waveform")
        self.assertEqual(res["resolution"], "1280x720")
        self.assertGreaterEqual(res["duration_seconds"], 1.9)

    def test_export_spectrum_mode(self) -> None:
        out = self.tmp / "spectrum.mp4"
        res = export_track_mp4(self.wav, out, style="spectrum", resolution="1280x720")
        self.assertTrue(out.is_file())
        self.assertGreater(res["size_bytes"], 2048)
        self.assertEqual(res["style"], "spectrum")
        self.assertEqual(res["resolution"], "1280x720")
        self.assertGreaterEqual(res["duration_seconds"], 1.9)

    def test_export_1080p_black_mode(self) -> None:
        out = self.tmp / "fullhd.mp4"
        res = export_track_mp4(self.wav, out, style="black", resolution="1920x1080")
        self.assertTrue(out.is_file())
        self.assertGreater(res["size_bytes"], 2048)
        self.assertEqual(res["resolution"], "1920x1080")


if __name__ == "__main__":
    unittest.main()
