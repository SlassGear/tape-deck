"""Moving songs, settings, runtime and weights to another folder."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from tape_deck import cli, data_folder, home_move
from tape_deck.client import AceMusicManager, ProjectPaths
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
        (self.home / "configs").mkdir()
        self.put("src/mine.py", "not data")

    def put(self, name: str, content: bytes | str) -> Path:
        path = self.home / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
        return path

    def everything(self) -> dict[str, bytes]:
        return {str(p.relative_to(self.home)): p.read_bytes() for p in sorted(self.home.rglob("*")) if p.is_file() and p.name != data_folder.LOCK}

    def test_move_and_back(self) -> None:
        steps: list[tuple[str, int, int]] = []
        self.disk.mkdir()
        self.assertEqual(move(self.home, self.disk, progress=lambda *step: steps.append(step)), self.disk)
        self.assertEqual({step[0] for step in steps if step[1] == step[2]}, {"copy", "verify"})
        self.assertEqual(sorted(p.name for p in self.home.iterdir()), ["configs", CHOICE, data_folder.LOCK, "src", "worker.log"])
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
        with self.assertRaisesRegex(DataFolderError, "Wait"):
            worker.handle("data.move", {"path": str(self.disk)})
        worker._update_job(job["id"], status="complete")
        self.assertEqual(worker.handle("data.move", {"path": str(self.disk)})["path"], str(self.disk))
        with self.assertRaisesRegex(DataFolderError, "being moved"):
            worker.handle("setup.set", {"port": 1})
        self.assertFalse((self.home / "studio_settings.json").exists())
        again = StudioWorker(home_dir=data_folder.data_folder(self.home), fixture_mode=True)
        self.addCleanup(again.shutdown)
        self.assertEqual([t["id"] for t in again.tracks], ["a"])

    def test_a_tracked_file_of_a_checkout_survives_the_way_back(self) -> None:
        tracked = self.put("configs/showcase.json", "tracked")
        move(self.home, self.disk)
        with self.assertRaises(InterruptedError):
            move(self.home, self.home, cancelled=lambda: True)
        self.assertEqual(tracked.read_text(), "tracked")
        move(self.home, self.home)
        self.assertEqual((tracked.read_text(), self.song.is_file()), ("tracked", True))

    def test_a_large_library_moves_completely(self) -> None:
        track = {"id": "a", "audio_path": str(self.song), "notes": "x" * (home_move._MAX_JSON_BYTES + 1)}
        self.put("tracks_index.json", json.dumps([track]))
        move(self.home, self.disk)
        self.assertEqual(json.loads((self.disk / "tracks_index.json").read_text())[0]["audio_path"], str(self.disk / "outputs/library/song.mp3"))

    def test_a_library_that_cannot_be_read_stops_the_move(self) -> None:
        self.put("tracks_index.json", "[{")
        before = self.everything()
        with self.assertRaisesRegex(DataFolderError, "tracks_index.json"):
            move(self.home, self.disk)
        self.assertEqual((self.everything(), self.disk.exists()), (before, False))

    def test_a_move_that_was_killed_starts_over(self) -> None:
        code = (
            "import os, sys; from pathlib import Path; from tape_deck import data_folder as d; seen = []\n"
            "d.move(Path(sys.argv[1]), Path(sys.argv[2]), progress=lambda *step: seen.append(step) or (step[-2] > 3000 and os._exit(9)))"
        )
        before = self.everything()
        self.assertEqual(subprocess.run([sys.executable, "-c", code, self.home, self.disk], env=self.env()).returncode, 9)
        self.assertTrue(any(self.disk.iterdir()))
        self.assertEqual({k: v for k, v in self.everything().items() if k in before}, before)
        self.assertEqual(move(self.home, self.disk), self.disk)
        self.assertEqual((self.disk / "outputs/library/song.mp3").read_bytes(), b"song" * 1000)
        self.assertTrue((self.disk / "models/dit/x.safetensors").is_file())

    def test_a_kill_during_the_deletion_leaves_nothing_in_the_way(self) -> None:
        with mock.patch("tape_deck.data_folder.shutil.rmtree", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            move(self.home, self.disk)
        self.assertEqual(describe(self.home)["path"], str(self.disk))
        self.assertEqual(move(self.home, self.home), self.home)
        self.assertTrue(self.song.is_file())

    def test_old_leftovers_never_take_new_songs_along(self) -> None:
        with mock.patch("tape_deck.data_folder.shutil.rmtree", side_effect=OSError):
            move(self.home, self.disk)
        (self.home / CHOICE).unlink()  # As the message about a missing disk says.
        self.put("tracks_index.json", "[]")
        fresh = self.put("outputs/library/fresh.mp3", b"new")
        move(self.home, self.disk)  # Holds songs already, so this folder is left alone.
        self.assertEqual(move(self.home, self.home), self.home)
        self.assertEqual(fresh.read_bytes(), b"new")
        self.assertTrue((self.disk / "outputs/library/song.mp3").is_file())

    def test_everything_is_on_the_disk_before_the_switch(self) -> None:
        flushed: list[bool] = []
        with mock.patch("tape_deck.data_folder._flush", side_effect=lambda files: flushed.append((self.home / CHOICE).exists())):
            move(self.home, self.disk)
        self.assertEqual(flushed, [False, False, True])  # Copies, rewritten files, the note.

    def test_a_locked_file_does_not_fail_a_finished_move(self) -> None:
        unlink = Path.unlink

        def locked(path: Path, missing_ok: bool = False) -> None:
            if path == self.home / "studio_settings.json":
                raise PermissionError("in use")
            unlink(path, missing_ok=missing_ok)

        with mock.patch.object(Path, "unlink", locked):
            self.assertEqual(move(self.home, self.disk), self.disk)
        self.assertEqual(describe(self.home)["path"], str(self.disk))
        self.assertEqual(move(self.home, self.home), self.home)  # The leftover is not in the way.

    @unittest.skipIf(os.name == "nt", "links need a right on Windows")
    def test_a_disk_without_links_is_refused_before_the_copy(self) -> None:
        (self.home / ".runtime/python").symlink_to("abc")
        copied: list[int] = []
        with mock.patch("tape_deck.data_folder.os.symlink", side_effect=PermissionError(1, "Operation not permitted")):
            with self.assertRaisesRegex(DataFolderError, "exFAT"):
                move(self.home, self.disk, progress=lambda *step: copied.append(step[-2]))
        self.assertEqual((sum(copied), self.disk.exists()), (0, False))

    def test_progress_ends_at_the_total_without_hard_links(self) -> None:
        steps: list[tuple] = []
        with mock.patch("tape_deck.data_folder.os.link", side_effect=OSError):
            move(self.home, self.disk, progress=lambda *step: steps.append(step[-2:]))
        self.assertLessEqual(max(done - total for done, total in steps), 0)
        self.assertEqual(steps[-1][0], steps[-1][1])

    @unittest.skipIf(os.name == "nt", "stands in for a junction")
    def test_a_junction_is_made_again_and_its_content_kept(self) -> None:
        shared = self.tmp / "shared"
        (self.home / "models").rename(shared)
        (self.home / "models").symlink_to(shared)
        api = mock.Mock(CreateJunction=lambda goal, link: os.symlink(goal, link))
        with mock.patch.dict(sys.modules, _winapi=api), mock.patch.object(home_move, "_is_junction", lambda path: path.name == "models" and os.path.islink(path)), \
                mock.patch.object(Path, "is_symlink", lambda path: path.name != "models" and os.path.islink(path)), \
                mock.patch.object(data_folder.os, "rmdir", os.unlink):
            move(self.home, self.disk)
        self.assertEqual(os.readlink(self.disk / "models"), str(shared))
        self.assertEqual((shared / "dit/x.safetensors").read_bytes(), b"weights")
        self.assertFalse(os.path.lexists(self.home / "models"))

    def env(self) -> dict[str, str]:
        source = str(Path(data_folder.__file__).resolve().parents[1])
        return {**os.environ, "PYTHONPATH": source, "HOME": str(self.tmp), "USERPROFILE": str(self.tmp), "TAPE_DECK_HOME": str(self.home),
                "TAPE_DECK_TEST_MODE": "fixture", "SLASSGEAR_HOME": str(self.tmp / "slassgear")}

    def test_the_app_and_the_command_line_know_of_each_other(self) -> None:
        run = lambda *args: subprocess.run([sys.executable, "-m", "tape_deck.cli", *map(str, args)], env=self.env(), capture_output=True, text=True)  # noqa: E731
        with subprocess.Popen([sys.executable, "-m", "tape_deck.worker", "--home", str(self.home)], env=self.env(), text=True,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as app:
            app.stdin.write('{"id": 1, "method": "data.get"}\n')
            app.stdin.flush()
            self.assertIn(str(self.home), app.stdout.readline())
            moved = run("data", "--move", self.disk)
            app.stdin.close()
        self.assertEqual(moved.returncode, 1, moved.stderr)
        self.assertIn("Close Tape Deck", moved.stderr)
        self.assertTrue(self.song.is_file())
        self.assertEqual(run("data", "--move", self.disk).returncode, 0)

        code = (
            "import sys; from pathlib import Path; from tape_deck import data_folder as d\n"
            "with d.InUse(Path(sys.argv[1])).alone(): print('ready', flush=True); sys.stdin.read()"
        )
        with subprocess.Popen([sys.executable, "-c", code, str(self.home)], env=self.env(), text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as mover:
            self.assertEqual(mover.stdout.readline(), "ready\n")
            for command in (["presets"], ["data"]):
                refused = run(*command)
                self.assertEqual(refused.returncode, 1)
                self.assertIn("being moved", refused.stderr)
            mover.stdin.close()
        self.assertEqual(run("presets").returncode, 0)

    def test_nothing_starts_while_a_move_begins(self) -> None:
        worker = StudioWorker(home_dir=self.home, fixture_mode=True)
        self.addCleanup(worker.shutdown)
        entered, leave = threading.Event(), threading.Event()
        with mock.patch.object(worker.library, "refresh", side_effect=lambda **_k: entered.set() or leave.wait(20)):
            call = threading.Thread(target=worker.handle, args=("library.refresh", {}))
            call.start()  # Has no job.
            entered.wait(20)
            try:
                with self.assertRaisesRegex(Exception, "Wait"):
                    worker.handle("data.move", {"path": str(self.disk)})
            finally:
                leave.set()
                call.join()

        refused: list[str] = []

        def stop() -> None:
            try:
                worker.handle("setup.set", {"port": 1})
            except Exception as exc:
                refused.append(str(exc))

        worker.fixture_mode = False
        with mock.patch.object(worker.manager, "service_status", return_value={"running": True}), mock.patch.object(worker.manager, "stop_service", side_effect=stop):
            worker.handle("data.move", {"path": str(self.disk)})
        worker.fixture_mode = True
        self.assertRegex(refused[0], "being moved")

    def test_closing_the_app_waits_for_the_way_back(self) -> None:
        worker = StudioWorker(home_dir=self.home, fixture_mode=True)
        entered, problems = threading.Event(), []
        real = data_folder.copy_file

        def slow(*args, **kwargs):
            entered.set()
            worker._shutting_down.wait(20)
            return real(*args, **kwargs)

        def run() -> None:
            try:
                worker.handle("data.move", {"path": str(self.disk)})
            except BaseException as exc:
                problems.append(exc)

        with mock.patch.object(data_folder, real.__name__, slow):
            thread = threading.Thread(target=run, daemon=True)
            thread.start()
            entered.wait(20)
            worker.shutdown()
            left = self.disk.exists()
            thread.join(20)
        self.assertFalse(left)
        self.assertIsInstance(problems[0], InterruptedError)

    def test_a_missing_folder_with_the_music_model_is_explained_and_not_made(self) -> None:
        gone = self.tmp / "unplugged" / "models"
        self.put("studio_settings.json", json.dumps({"models_dir": str(gone)}))
        worker = StudioWorker(home_dir=self.home, fixture_mode=True)
        self.addCleanup(worker.shutdown)
        worker.handle("setup.set", {"models_dir": str(gone), "port": 24999})  # The form sends every field.
        manager = AceMusicManager(ProjectPaths.discover(self.home, models_dir=gone))
        for call in (manager.start_service, manager.download_models, manager.install_audio_encoder):
            with mock.patch.object(manager, "run_native"), mock.patch.object(manager, "service_status", return_value={}), self.assertRaisesRegex(Exception, "Connect that disk"):
                call()
        with mock.patch.dict(os.environ, {"TAPE_DECK_HOME": str(self.home)}):
            self.assertEqual(cli.main(["presets"]), 0)
        self.assertFalse(gone.parent.exists())


if __name__ == "__main__":
    unittest.main()
