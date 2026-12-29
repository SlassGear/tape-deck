"""Moving songs, settings, runtime and weights to another folder."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tape_deck import data_folder
from tape_deck.client import AceMusicError, ProjectPaths
from tape_deck.data_folder import CHOICE, DataFolderError, describe, move
from tape_deck.worker import StudioWorker


class DataFolderTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="tape-deck-data-")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.home, self.disk = self.tmp / "home", self.tmp / "big disk"
        self.song = self.put("outputs/library/song.mp3", b"song" * 1000)
        self.put("outputs/library/song.json", json.dumps({"path": str(self.song)}))
        self.put("tracks_index.json", json.dumps([{"id": "a", "audio_path": str(self.song)}]))
        self.put("studio_settings.json", json.dumps({"models_dir": str(self.home / "models")}))
        self.put("models/dit/x.safetensors", b"weights")
        self.put(".cache/uv/x", b"cache")
        self.put(".runtime/abc/venv/pyvenv.cfg", f"home = {self.home / '.runtime' / 'python'}\n")
        os.link(self.put(".runtime/cache/lib.so", b"l" * 5000), self.home / ".runtime/abc/venv/lib.so")
        self.put("worker.log", "log")
        self.put("src/mine.py", "not data")

    def put(self, name: str, content: bytes | str) -> Path:
        path = self.home / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
        return path

    def everything(self) -> dict[str, bytes]:
        return {str(p.relative_to(self.home)): p.read_bytes() for p in sorted(self.home.rglob("*")) if p.is_file()}

    def test_move_and_back(self) -> None:
        steps: list[tuple[int, int]] = []
        self.disk.mkdir()
        self.assertEqual(move(self.home, self.disk, progress=lambda *step: steps.append(step)), self.disk)
        self.assertEqual(steps[-1][0], steps[-1][1])
        self.assertEqual(sorted(p.name for p in self.home.iterdir()), [CHOICE, "src", "worker.log"])
        self.assertFalse((self.disk / ".cache").exists())
        song = json.loads((self.disk / "tracks_index.json").read_text())[0]["audio_path"]
        self.assertEqual(song, str(self.disk / "outputs" / "library" / "song.mp3"))
        self.assertEqual(Path(song).read_bytes(), b"song" * 1000)
        self.assertEqual(json.loads((self.disk / "studio_settings.json").read_text())["models_dir"], str(self.disk / "models"))
        runtime = self.disk / ".runtime"
        self.assertEqual((runtime / "abc/venv/pyvenv.cfg").read_text(), f"home = {runtime / 'python'}\n")
        self.assertTrue(os.path.samefile(runtime / "cache/lib.so", runtime / "abc/venv/lib.so"))  # Still one file.
        with mock.patch.dict(os.environ, {"TAPE_DECK_HOME": str(self.home)}):
            self.assertEqual(ProjectPaths.discover().outputs_dir, self.disk / "outputs")

        self.assertEqual(move(self.home, self.home), self.home)
        self.assertFalse((self.home / CHOICE).exists())
        self.assertTrue(self.song.is_file())
        self.assertEqual(list(self.disk.iterdir()), [])

    def test_a_folder_with_other_files_gets_one_inside(self) -> None:
        (self.disk / "photos").mkdir(parents=True)
        self.assertEqual(move(self.home, self.disk), self.disk / "tape-deck")

    def test_a_folder_that_has_songs_is_used_as_it_is(self) -> None:
        self.disk.mkdir()
        (self.disk / "tracks_index.json").write_text("[]")
        self.assertEqual(move(self.home, self.disk), self.disk)
        self.assertTrue(self.song.is_file())
        self.assertEqual((self.disk / "tracks_index.json").read_text(), "[]")

    @unittest.skipIf(os.name == "nt", "links need a right on Windows")
    def test_linked_weights_stay_where_they_are(self) -> None:
        shared = self.tmp / "shared"
        (self.home / "models").rename(shared)
        (self.home / "models").symlink_to("../shared")
        move(self.home, self.disk)
        self.assertEqual((self.disk / "models").resolve(), shared)
        self.assertEqual((shared / "dit/x.safetensors").read_bytes(), b"weights")
        self.assertFalse(os.path.lexists(self.home / "models"))

    def test_nothing_changes_when_it_does_not_work(self) -> None:
        before = self.everything()
        full = mock.patch("tape_deck.data_folder.shutil.disk_usage", return_value=mock.Mock(free=10))
        wrong = mock.patch("tape_deck.data_folder.shutil.copystat", side_effect=lambda source, target: target.write_bytes(b"other"))
        for name, patch, options, error in (
            ("full", full, {}, DataFolderError), ("damaged", wrong, {}, DataFolderError),
            ("cancelled", mock.patch.dict(os.environ), {"cancelled": lambda: True}, InterruptedError),
        ):
            for existing in (False, True):
                if existing:
                    self.disk.mkdir()
                with self.subTest(name, existing=existing), patch, self.assertRaises(error):
                    move(self.home, self.disk, **options)
                self.assertEqual(self.everything(), before)
                self.assertEqual([*self.disk.iterdir()] if existing else self.disk.exists(), [] if existing else False)
                if existing:
                    self.disk.rmdir()
        with self.assertRaisesRegex(DataFolderError, "outside"):
            move(self.home, self.home / "outputs" / "new")
        self.assertEqual(self.everything(), before)

    def test_a_disk_that_is_not_connected(self) -> None:
        move(self.home, self.disk)
        self.disk.rename(self.tmp / "unplugged")
        with self.assertRaisesRegex(DataFolderError, "Connect that disk"):
            describe(self.home)
        with mock.patch.dict(os.environ, {"TAPE_DECK_HOME": str(self.home)}), self.assertRaises(DataFolderError):
            ProjectPaths.discover()

    def test_worker(self) -> None:
        worker = StudioWorker(home_dir=self.home, fixture_mode=True)
        self.addCleanup(worker.shutdown)
        self.assertEqual(worker.handle("data.get", {})["path"], str(self.home))
        job, _cancel = worker._create_job("generate", "song")
        with self.assertRaisesRegex(AceMusicError, "Wait"):
            worker.handle("data.move", {"path": str(self.disk)})
        worker._update_job(job["id"], status="complete")
        self.assertEqual(worker.handle("data.move", {"path": str(self.disk)})["path"], str(self.disk))
        with self.assertRaisesRegex(AceMusicError, "being moved"):
            worker.handle("setup.set", {"port": 1})
        self.assertFalse((self.home / "studio_settings.json").exists())
        again = StudioWorker(home_dir=data_folder.data_folder(self.home), fixture_mode=True)
        self.addCleanup(again.shutdown)
        self.assertEqual([t["id"] for t in again.tracks], ["a"])


if __name__ == "__main__":
    unittest.main()
