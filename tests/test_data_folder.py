"""Moving songs, settings, runtime and weights to another folder."""

from __future__ import annotations

import contextlib
import errno
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import traceback
import unittest
from pathlib import Path
from unittest import mock

from tape_deck import cli, data_folder, home_move
from tape_deck.client import AceMusicManager, ProjectPaths
from tape_deck.data_folder import CHOICE, DataFolderError, InUse, describe, move
from tape_deck.worker import StudioWorker


class DataFolderTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="tape-deck-data-")
        self.addCleanup(tmp.cleanup)
        self.fill(Path(tmp.name).resolve())

    def fill(self, tmp: Path) -> None:
        self.tmp = tmp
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

    def test_what_came_during_the_copy_is_not_deleted_with_the_originals(self) -> None:
        for name, content in (("outputs/library/new.mp3", b"a new song"), ("outputs/library/song.mp3", b"edited"), ("custom_presets.json", b"[1]")):
            with self.subTest(name):
                written = False

                def write(stage: str, _done: int, _total: int) -> None:
                    nonlocal written
                    if stage == "verify" and not written:
                        written = True
                        self.put(name, content)

                with self.assertRaises(DataFolderError) as caught:
                    move(self.home, self.disk, progress=write)
                self.assertEqual(caught.exception.key, "data.error.changed")
                self.assertEqual((self.home / name).read_bytes(), content)
                self.assertEqual(describe(self.home)["path"], str(self.home))
                self.assertFalse(self.disk.exists())
        move(self.home, self.disk)
        self.assertEqual((self.disk / "outputs/library/new.mp3").read_bytes(), b"a new song")

    def test_damaged_lists_that_were_kept_move_too(self) -> None:
        kept = {name: self.put(name, f"{name} {{").read_bytes() for name in ("tracks_index.json.old", "studio_settings.json.old-2")}
        song = str(self.home / "outputs/library/song.mp3")
        odd = self.put("tracks_index.json.old-2", json.dumps([{"id": "s", "audio_path": song}, 5]))
        surrogate = self.put("tracks_index.json.old-3", json.dumps([song, "\ud800"]))  # JSON, but not to be written as UTF-8.
        kept[surrogate.name], written = surrogate.read_bytes(), odd.stat().st_mtime_ns
        self.put("custom_presets.json", "\ufeff" + json.dumps([{"id": "p", "sample": str(self.home / "outputs/library/song.mp3")}]))
        move(self.home, self.disk)
        for name, content in kept.items():
            self.assertEqual((self.disk / name).read_bytes(), content)
            self.assertFalse((self.home / name).exists())
        moved = self.disk / odd.name
        self.assertEqual(json.loads(moved.read_text()), [{"id": "s", "audio_path": str(self.disk / "outputs/library/song.mp3")}, 5])
        self.assertEqual(moved.stat().st_mtime_ns, written)
        self.assertEqual(json.loads((self.disk / "custom_presets.json").read_text())[0]["sample"], str(self.disk / "outputs/library/song.mp3"))

    def test_the_program_folder_is_refused(self) -> None:
        program = self.tmp / "program"
        module = program / "resources" / "studio" / "source" / "tape_deck" / "data_folder.py"
        module.parent.mkdir(parents=True)
        worker = StudioWorker(home_dir=self.home, fixture_mode=True)
        self.addCleanup(worker.shutdown)
        kit = lambda method, **params: worker.kit_service.call(1, method, params, lambda _s: None)["problem"]["key"]  # noqa: E731
        inside = str(program / "data")
        before = self.everything()
        with mock.patch.object(data_folder, "__file__", str(module)):
            for folder in (program, program / "data", program / "a" / ".." / "data"):
                with self.subTest(str(folder)), self.assertRaises(DataFolderError) as caught:
                    move(self.home, folder)
                self.assertEqual(caught.exception.key, "data.error.program")
            with self.assertRaises(DataFolderError):
                worker.handle("setup.set", {"models_dir": inside})
            for method, params in (
                ("model.choose", {"component": "panns-mnv2", "path": inside}), ("locations.set", {"kind": "models", "path": inside}),
                ("locations.move", {"kind": "models", "path": inside}), ("bundle.create", {"folder": inside, "features": []}),
                ("bundle.import", {"path": inside, "reference": True}),
            ):
                self.assertEqual(kit(method, **params), "data.error.program", method)
            self.assertFalse((program / "data").exists())
            self.assertEqual(self.everything(), before)
            move(self.home, self.tmp / "program files")
        self.assertIsNone(data_folder.program_folder())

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

    def test_a_worker_whose_disk_goes_right_after_the_switch_ends(self) -> None:
        for name, broken in (("describe", "describe"), ("settle", "_drop")):
            with self.subTest(name), tempfile.TemporaryDirectory(prefix="tape-deck-data-") as tmp:
                self.fill(Path(tmp).resolve())
                worker, whole = StudioWorker(home_dir=self.home, fixture_mode=True), self.library()
                real = getattr(data_folder, broken)

                def gone(*args, real=real):
                    if (self.home / CHOICE).exists() and self.disk.exists():
                        self.disk.rename(self.tmp / "unplugged")
                        raise OSError(errno.EIO, "Input/output error") if real.__name__ == "_drop" else DataFolderError("offline", "gone")
                    return real(*args)

                with mock.patch.object(data_folder, broken, gone):
                    try:
                        self.assertEqual(worker.handle("data.move", {"path": str(self.disk)})["path"], str(self.disk))
                    except DataFolderError as exc:
                        self.assertTrue(exc.ended)
                with self.assertRaisesRegex(DataFolderError, "being moved"):
                    worker.handle("setup.set", {"port": 1})
                worker.shutdown()
                self.assertFalse((self.home / "studio_settings.json").exists())
                (self.tmp / "unplugged").rename(self.disk)
                InUse(self.home).close()
                self.assertEqual(self.library(), whole)

    def test_a_failed_move_leaves_the_worker_working(self) -> None:
        worker = StudioWorker(home_dir=self.home, fixture_mode=True)
        self.addCleanup(worker.shutdown)
        with mock.patch.object(data_folder, "_copy", side_effect=OSError(errno.EIO, "Input/output error")), self.assertRaises(DataFolderError) as caught:
            worker.handle("data.move", {"path": str(self.disk)})
        self.assertFalse(caught.exception.ended)
        worker.handle("setup.set", {"port": 1})

    def test_originals_stay_while_the_copy_is_not_there(self) -> None:
        """The disk goes away while the copies get their real names, and what was not written yet is lost."""
        whole, real = self.library(), data_folder._flush
        for mounted in (False, True):  # An empty folder may be where a disk was.
            with self.subTest(mounted=mounted):
                def flush(files: list[Path]) -> None:
                    real(files)
                    if (self.home / CHOICE).exists() and self.disk.exists():
                        incoming = self.disk / data_folder.INCOMING
                        for path in [p for p in self.disk.iterdir() if p != incoming]:
                            path.rename(incoming / path.name)
                        self.disk.rename(self.tmp / "unplugged")
                        if mounted:
                            self.disk.mkdir()

                with mock.patch.object(data_folder, "_flush", flush), contextlib.suppress(DataFolderError):
                    move(self.home, self.disk)
                self.assertTrue(any(self.home.rglob("song.mp3")))
                if mounted:
                    self.disk.rmdir()
                (self.tmp / "unplugged").rename(self.disk)
                InUse(self.home).close()
                self.assertEqual((describe(self.home)["path"], self.library()), (str(self.disk), whole))
                move(self.home, self.home)

    def test_the_only_copy_is_not_deleted_as_a_leftover(self) -> None:
        whole = self.library()
        move(self.home, self.disk)
        incoming = self.disk / data_folder.INCOMING
        incoming.mkdir()
        for path in [p for p in self.disk.iterdir() if p != incoming]:
            path.rename(incoming / path.name)
        (incoming / "move.json").write_text(json.dumps({"home": str(self.home), "complete": True}))
        InUse(self.home).close()
        self.assertEqual(self.library(), whole)

    def test_a_folder_that_cannot_be_written_out_keeps_the_originals(self) -> None:
        real = os.fsync

        def fsync(number: int) -> None:
            if (self.home / CHOICE).exists():  # Of a folder, or on Windows of the note itself.
                raise OSError(errno.EIO, "Input/output error")
            real(number)

        with mock.patch.object(os, "fsync", fsync), self.assertRaises(DataFolderError):
            move(self.home, self.disk)
        self.assertTrue((self.home / data_folder.ASIDE / "outputs/library/song.mp3").is_file())

    def test_files_are_written_out_one_by_one_without_a_sync_call(self) -> None:
        """As on Windows, which has no call for everything at once."""
        if hasattr(os, "sync"):
            self.addCleanup(setattr, os, "sync", os.sync)
            del os.sync
        whole, real = self.library(), data_folder.copy_file
        self.assertFalse((self.home / "custom_presets.json").exists())

        def lose(source: Path, target: Path, advance) -> bytes:
            digest = real(source, target, advance)
            if source == self.song:
                target.unlink()
            return digest

        with mock.patch.object(data_folder, "copy_file", lose), self.assertRaisesRegex(DataFolderError, "nothing was changed"):
            move(self.home, self.disk)
        self.assertEqual((self.library(), describe(self.home)["path"]), (whole, str(self.home)))

        move(self.home, self.disk)
        self.assertEqual((self.library(), describe(self.home)["path"]), (whole, str(self.disk)))
        move(self.home, self.home)
        self.assertFalse((self.home / CHOICE).exists())
        incoming = self.home / data_folder.INCOMING  # A copy whose new names were lost, and no note to flush.
        incoming.mkdir()
        for name in ("outputs", "tracks_index.json"):
            (self.home / name).rename(incoming / name)
        (incoming / "move.json").write_text(json.dumps({"home": str(self.home), "complete": True}))
        InUse(self.home).close()
        self.assertEqual(self.library(), whole)

    def test_originals_beat_lone_settings(self) -> None:
        for where in ("disk", "home"):
            with self.subTest(where), tempfile.TemporaryDirectory(prefix="tape-deck-data-") as tmp:
                self.fill(Path(tmp).resolve())
                whole = self.library()
                stop = {"side_effect": [None, KeyboardInterrupt]} if where == "disk" else {"return_value": None}
                with mock.patch.object(data_folder, "_settle", **stop), contextlib.suppress(KeyboardInterrupt, DataFolderError):
                    if where == "home":
                        with mock.patch.object(data_folder, "_choose", side_effect=OSError("killed")):
                            move(self.home, self.disk, use=self.nobody())
                    else:
                        move(self.home, self.disk, use=self.nobody())
                if where == "disk":  # The app ran once on an empty folder in the place of the disk.
                    self.disk.rename(self.tmp / "unplugged")
                    self.disk.mkdir()
                lone = (self.disk if where == "disk" else self.home) / "studio_settings.json"
                lone.write_text('{"port": 5}')
                InUse(self.home).close()
                self.assertEqual((describe(self.home)["path"], self.library()), (str(self.home), whole))
                self.assertIn('{"port": 5}', [p.read_text() for p in lone.parent.glob("studio_settings*")])

    def nobody(self) -> InUse:
        use = InUse.__new__(InUse)
        use._file = -1
        return use

    def test_a_folder_below_a_missing_one_is_not_made(self) -> None:
        with self.assertRaisesRegex(DataFolderError, "does not exist"):
            move(self.home, self.tmp / "missing disk" / "new")
        self.assertFalse((self.tmp / "missing disk").exists())

    def test_old_data_that_was_left_is_named(self) -> None:
        with mock.patch("tape_deck.data_folder.shutil.rmtree", side_effect=PermissionError("in use")):
            move(self.home, self.disk)
        self.assertEqual(describe(self.home)["left"], str(self.home / data_folder.OLD))
        InUse(self.home).close()
        self.assertEqual(describe(self.home)["left"], "")

    def moved_then_lost(self, step: int, how: str) -> None:
        """From one disk to another, cut off `step` changes after the note; then the first disk is gone for good, the user
        deletes the note as the message says, and works in the home folder."""
        first, note = self.tmp / "first", self.home / CHOICE
        move(self.home, first)
        child = os.fork()
        if not child:
            try:
                count, on = 0, False

                def counted(real):
                    def call(*args, **kwargs):
                        nonlocal count
                        count += on
                        if on and count == step and how == "killed":
                            os._exit(9)
                        if on and count >= step:
                            raise OSError(errno.EIO, "Input/output error")
                        return real(*args, **kwargs)
                    return call

                choose = data_folder._choose

                def chosen(*args) -> None:
                    nonlocal on
                    choose(*args)
                    on = True

                data_folder._choose = chosen
                for name in ("mkdir", "rename", "replace", "unlink", "rmdir", "fsync"):
                    setattr(os, name, counted(getattr(os, name)))
                move(self.home, self.disk)
            finally:
                os._exit(0)
        os.waitpid(child, 0)
        if first.exists():
            first.rename(self.tmp / "gone for good")
        note.unlink()

    @unittest.skipUnless(hasattr(os, "fork"), "needs fork")
    @mock.patch("os.fsync", lambda number: None)
    @mock.patch.object(data_folder, "_flush", lambda files: None)
    def test_a_complete_copy_is_never_deleted_for_another(self) -> None:
        for how in ("killed", "disk gone"):
            for step in range(1, 16):
                for work in ("studio_settings.json", "tracks_index.json"):
                    with self.subTest(how=how, step=step, work=work), tempfile.TemporaryDirectory(prefix="tape-deck-kill-") as tmp:
                        self.fill(Path(tmp).resolve())
                        count = len([p for p in self.home.rglob("*") if p.is_file() and ".cache" not in p.parts and "src" not in p.parts and p.name != "worker.log"])
                        self.moved_then_lost(step, how)
                        self.put(work, "[]" if work.startswith("tracks") else "{}")
                        InUse(self.home).close()
                        with contextlib.suppress(DataFolderError):
                            move(self.home, self.disk)
                        kept = [p for p in self.disk.rglob("*") if p.is_file() and p.name != "move.json"]
                        self.assertTrue(any(p.name == "song.mp3" for p in kept))
                        self.assertGreaterEqual(len(kept), count)

    def test_the_advice_for_what_is_left_works(self) -> None:
        for name, more in ((data_folder.INCOMING, {"complete": True}), (data_folder.ASIDE, {"target": "x"})):
            with self.subTest(name), tempfile.TemporaryDirectory(prefix="tape-deck-data-") as tmp:
                self.fill(Path(tmp).resolve())
                move(self.home, self.disk)
                whole, left = self.library(), self.disk / name
                left.mkdir()
                for path in [p for p in self.disk.iterdir() if p != left]:
                    path.rename(left / path.name)
                (left / "move.json").write_text(json.dumps({"home": str(self.home), **more}))
                (self.home / CHOICE).unlink()
                with self.assertRaisesRegex(DataFolderError, "choose that folder again"):
                    move(self.home, self.disk)
                for path in list(left.iterdir()):
                    path.rename(self.disk / path.name)
                self.assertEqual(move(self.home, self.disk), self.disk)
                self.assertEqual(self.library(), whole)

    def test_a_partial_copy_is_not_put_into_place(self) -> None:
        move(self.home, self.disk)
        copy = data_folder.copy_file

        def killed(source: Path, target: Path, advance) -> bytes:
            copy(source, target, advance)
            raise KeyboardInterrupt

        with mock.patch.object(data_folder, "copy_file", killed), mock.patch.object(data_folder, "_take_back"), self.assertRaises(KeyboardInterrupt):
            move(self.home, self.home)
        self.disk.rename(self.tmp / "unplugged")
        (self.home / CHOICE).unlink()
        InUse(self.home).close()
        self.assertEqual({p.name for p in self.home.iterdir()} & {*data_folder._DATA, data_folder.INCOMING}, set())

    def test_a_disk_that_vanishes_before_the_copy_keeps_the_originals(self) -> None:
        self.disk.mkdir()
        before, usage = self.everything(), shutil.disk_usage

        def vanish(path: Path) -> object:
            if (self.disk / data_folder.INCOMING).exists():
                self.disk.rename(self.tmp / "unplugged")
                self.disk.mkdir()
            return usage(self.disk)

        with mock.patch("tape_deck.data_folder.shutil.disk_usage", vanish), self.assertRaises(DataFolderError):
            move(self.home, self.disk)
        self.assertEqual((self.everything(), list(self.disk.iterdir())), (before, []))

    def test_a_copy_that_is_not_needed_and_half_deleted_is_not_called_complete(self) -> None:
        move(self.home, self.disk)
        whole = self.library()
        with mock.patch.object(data_folder, "_choose", side_effect=OSError("full")), \
                mock.patch("tape_deck.data_folder.shutil.rmtree", side_effect=PermissionError("in use")), self.assertRaises(DataFolderError):
            move(self.home, self.home)
        self.assertEqual(self.library(), whole)
        self.assertFalse((self.home / data_folder.INCOMING).exists())
        InUse(self.home).close()
        self.assertEqual(list(self.home.glob("tape-deck-*")), [])

    def test_commands_work_beside_the_app_while_something_is_kept(self) -> None:
        move(self.home, self.disk)
        mine = self.disk / data_folder.INCOMING
        for sort in ("folder", "file", "needed"):
            with self.subTest(sort):
                if sort == "folder":
                    mine.mkdir()
                    (mine / "mine.txt").write_text("mine")
                elif sort == "file":
                    mine.write_text("mine")
                else:
                    aside = self.home / data_folder.ASIDE
                    aside.mkdir()
                    (aside / "move.json").write_text(json.dumps({"home": str(self.home), "target": str(self.disk)}))
                    (aside / "custom_presets.json").write_text("[]")
                    (self.home / CHOICE).write_text(json.dumps({"path": str(self.disk), "from": str(self.home)}))
                app = InUse(self.home)
                try:
                    InUse(self.home).close()
                finally:
                    app.close()
                if sort == "folder":
                    self.assertEqual((mine / "mine.txt").read_text(), "mine")
                    shutil.rmtree(mine)
                elif sort == "file":
                    self.assertEqual(mine.read_text(), "mine")
                    mine.unlink()
                else:
                    self.assertTrue((aside / "custom_presets.json").is_file())

    @unittest.skipIf(os.name == "nt" or not os.geteuid(), "needs file modes")
    def test_a_target_in_a_folder_that_cannot_be_listed(self) -> None:
        closed = self.tmp / "closed"
        (closed / "disk").mkdir(parents=True)
        closed.chmod(0o311)
        self.addCleanup(closed.chmod, 0o755)
        self.assertEqual(move(self.home, closed / "disk"), closed / "disk")

    def test_a_file_with_the_name_of_our_folder_is_refused(self) -> None:
        self.disk.mkdir()
        for name in (data_folder.INCOMING, data_folder.ASIDE, data_folder.OLD):
            with self.subTest(name):
                (self.disk / name).write_text("mine")
                with self.assertRaises(DataFolderError) as caught:
                    move(self.home, self.disk)
                self.assertEqual((caught.exception.key, (self.disk / name).read_text()), ("data.error.unfinished", "mine"))
                (self.disk / name).unlink()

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

    def cut_off(self, step: int, target: Path | None = None, how: str = "killed") -> bool:
        """Move, or only start, in a process where the `step`th change on the disk ends it, fails, or fails like all after
        it. False when there are fewer."""
        child = os.fork()
        if child:
            return os.waitstatus_to_exitcode(os.waitpid(child, 0)[1]) != 0
        try:
            count, files = 0, io.open
            os.sync = os.fsync = lambda *_: None

            def counted(real):
                def call(*args, **kwargs):
                    nonlocal count
                    mode = args[1] if len(args) > 1 else kwargs.get("mode", "r")
                    if real is not files or how != "killed" or set(str(mode)) & set("wxa+"):
                        count += 1
                        if count == step and how == "killed":
                            os._exit(9)
                        if count == step or count > step and how == "disk gone":
                            raise OSError(errno.EIO, "Input/output error")
                    return real(*args, **kwargs)
                return call

            for name in ("mkdir", "rename", "replace", "unlink", "rmdir", "link", "symlink", "sync", "fsync"):
                setattr(os, name, counted(getattr(os, name)))
            io.open = counted(files)
            with contextlib.suppress(DataFolderError):
                move(self.home, target) if target else InUse(self.home).close()
            os._exit(0 if count < step else 8)
        except BaseException:
            traceback.print_exc()
            os._exit(1)

    def library(self) -> dict[str, bytes]:
        """What the app finds at its next start, below the data folder."""
        folder = data_folder.data_folder(self.home)
        found = {str(p.relative_to(folder)): (json.dumps(json.loads(p.read_text())).encode() if p.suffix == ".json" else p.read_bytes()) for name in ("outputs", "models", ".runtime", ".config") for p in sorted((folder / name).rglob("*")) if p.is_file()}
        for track in json.loads((folder / "tracks_index.json").read_text()):
            self.assertTrue(Path(track["audio_path"]).is_relative_to(folder), track)
            self.assertTrue(Path(track["audio_path"]).is_file(), track)
        for form in (json.dumps(str(folder))[1:-1], str(folder)):  # JSON doubles the backslashes of Windows.
            found = {name: data.replace(form.encode(), b"<data>") for name, data in found.items()}
        return found

    @unittest.skipUnless(hasattr(os, "fork"), "needs fork")
    @mock.patch("os.fsync", lambda number: None)
    @mock.patch.object(data_folder, "_flush", lambda files: None)  # Hundreds of times would take minutes.
    def test_a_move_cut_off_at_any_step_loses_nothing(self) -> None:
        for back in (False, True):
            for how, adds in (("killed", False), ("killed", True), ("one error", False), ("disk gone", False)):
                step, through = 0, False
                while not through:
                    step += 1
                    with self.subTest(back=back, how=how, adds=adds, step=step), tempfile.TemporaryDirectory(prefix="tape-deck-kill-") as tmp:
                        self.fill(Path(tmp).resolve())
                        if back:
                            move(self.home, self.disk)
                        whole, target = self.library(), self.home if back else self.disk
                        through = not self.cut_off(step, target, how)
                        mine = []
                        if adds:  # The user puts files wherever a folder looks like theirs.
                            mine = [folder / "outputs" / "mine.txt" for folder in (self.home, self.disk) if (folder / "outputs").is_dir()]
                            for file in mine:
                                file.write_text("mine")

                        InUse(self.home).close()  # The next start.
                        found = self.library()
                        found.pop("outputs/mine.txt", None)
                        self.assertEqual(found, whole)
                        self.assertEqual([file.read_text() for file in mine], ["mine"] * len(mine))
                        for folder in (self.home, self.disk):
                            self.assertEqual([p.name for p in folder.glob("tape-deck-*")] if folder.is_dir() else [], [])

                        folder = data_folder.data_folder(self.home)
                        song = folder / "outputs/library/new.mp3"
                        song.write_bytes(b"new")
                        tracks = json.loads((folder / "tracks_index.json").read_text())
                        (folder / "tracks_index.json").write_text(json.dumps([*tracks, {"id": "new", "audio_path": str(song)}]))
                        for wanted in (self.home if folder != self.home else self.disk, folder):
                            try:
                                move(self.home, wanted)
                            except DataFolderError:
                                self.assertTrue(adds)
                            after = self.library()
                            self.assertEqual(after.pop("outputs/library/new.mp3"), b"new")
                            after.pop("outputs/mine.txt", None)
                            self.assertEqual(after, whole)
                self.assertGreater(step, 25)

    @unittest.skipUnless(hasattr(os, "fork"), "needs fork")
    @mock.patch("os.fsync", lambda number: None)
    @mock.patch.object(data_folder, "_flush", lambda files: None)  # Hundreds of times would take minutes.
    def test_a_start_that_is_killed_too_loses_nothing(self) -> None:
        every = int(os.environ.get("TAPE_DECK_TEST_EVERY", "9"))  # 1 for all of them, which takes minutes.
        for back in (False, True):
            step, through = 1, False
            while not through:
                again, started = 0, False
                while not started and not through:
                    again += 1
                    with self.subTest(back=back, step=step, again=again), tempfile.TemporaryDirectory(prefix="tape-deck-kill-") as tmp:
                        self.fill(Path(tmp).resolve())
                        if back:
                            move(self.home, self.disk)
                        whole = self.library()
                        through = not self.cut_off(step, self.home if back else self.disk)
                        started = not self.cut_off(again)
                        InUse(self.home).close()
                        self.assertEqual(self.library(), whole)
                        for folder in (self.home, self.disk):
                            self.assertEqual([p.name for p in folder.glob("tape-deck-*")] if folder.is_dir() else [], [])
                step += every

    @unittest.skipIf(os.name == "nt" or not os.geteuid(), "needs file modes")
    def test_a_folder_that_cannot_be_read_stops_the_move(self) -> None:
        closed = self.put("outputs/closed/a.mp3", "a").parent
        closed.chmod(0)
        self.addCleanup(closed.chmod, 0o755)
        with self.assertRaisesRegex(DataFolderError, "closed"):
            move(self.home, self.disk)
        self.assertFalse(self.disk.exists())
        closed.chmod(0o755)
        self.assertTrue((closed / "a.mp3").is_file())

    def test_what_another_move_left_is_refused(self) -> None:
        another = self.tmp / "another"
        another.mkdir()
        for name in (data_folder.INCOMING, data_folder.ASIDE, data_folder.OLD):
            with self.subTest(name):
                left = self.disk / name
                left.mkdir(parents=True)
                (left / "move.json").write_text(json.dumps({"home": str(another), "target": "x", "made": False}))
                (left / "song.mp3").write_text("song")
                before = self.everything()
                with self.assertRaisesRegex(DataFolderError, "another"):
                    move(self.home, self.disk)
                self.assertEqual(self.everything(), before)
                self.assertEqual((left / "song.mp3").read_text(), "song")
                left.rename(self.tmp / name)

    def test_deletions_that_fail_never_delete_more(self) -> None:
        with mock.patch("tape_deck.data_folder.shutil.rmtree", side_effect=PermissionError("in use")):
            move(self.home, self.disk)
            whole = self.library()
            self.assertTrue((self.home / data_folder.OLD).is_dir())
            third = move(self.home, self.tmp / "third")
        self.assertEqual(self.library(), whole)
        for folder in (self.disk, self.home, third):  # Also over what is left there.
            self.assertEqual(move(self.home, folder), folder)
            self.assertEqual(self.library(), whole)
        self.assertEqual([p.name for folder in (self.home, self.disk, third) for p in folder.glob("tape-deck-*")], [])

    def test_a_copy_that_was_never_switched_to_is_not_a_library(self) -> None:
        self.disk.mkdir()
        with mock.patch.object(data_folder, "_choose", side_effect=KeyboardInterrupt), mock.patch.object(data_folder, "_take_back"), self.assertRaises(KeyboardInterrupt):
            move(self.home, self.disk)
        self.assertEqual([p.name for p in self.disk.iterdir()], [data_folder.INCOMING])
        InUse(self.home).close()
        new = self.put("outputs/library/new.mp3", b"new")
        move(self.home, self.disk)
        self.assertFalse(new.exists())
        self.assertEqual((self.disk / "outputs/library/new.mp3").read_bytes(), b"new")

    def test_another_disk_where_the_copy_was(self) -> None:
        with mock.patch.object(data_folder, "_settle", side_effect=[None, KeyboardInterrupt]), self.assertRaises(KeyboardInterrupt):
            move(self.home, self.disk, use=self.nobody())
        self.disk.rename(self.tmp / "unplugged")
        self.disk.mkdir()
        InUse(self.home).close()
        self.assertEqual((data_folder.data_folder(self.home), self.song.is_file()), (self.home, True))

    def test_a_mounted_view_of_the_data(self) -> None:
        alone = ["unshare", "-rm"]
        if not shutil.which("unshare") or subprocess.run([*alone, "mount", "--bind", str(self.home), str(self.tmp)], capture_output=True).returncode:
            self.skipTest("no mounts here")
        self.disk.mkdir()
        code = "import sys\nfrom pathlib import Path\nfrom tape_deck.data_folder import DataFolderError, move\ntry:\n    move(*map(Path, sys.argv[1:]))\nexcept DataFolderError as e:\n    print(e.key)\n"
        blind = "import tape_deck.data_folder as d\nd._inside = lambda *_: False\n"  # As on a disk without identities.
        for shown, target in (("outputs", "new"), ("outputs/library", ""), ("outputs/library", "new"), (".cache/uv", "new"), ("models/dit", "a")):
            for more in ("", blind):
                if more and not target:
                    continue  # Not empty, which is refused for itself.
                with self.subTest(shown=shown, target=target, blind=bool(more)):
                    before = self.everything()
                    done = subprocess.run(
                        [*alone, "sh", "-c", 'mount --bind "$1" "$2" && shift 2 && exec "$@"', "sh", str(self.home / shown), str(self.disk),
                         sys.executable, "-c", more + code, str(self.home), str(self.disk / target)], env=self.env(), capture_output=True, text=True, timeout=60)
                    self.assertEqual(done.stdout.strip(), "data.error.inside", done.stderr)
                    self.assertEqual(self.everything(), before)

    def test_files_added_after_a_failed_deletion_stay(self) -> None:
        with mock.patch("tape_deck.data_folder.shutil.rmtree", side_effect=PermissionError("in use")):
            move(self.home, self.disk)
        mine = self.put("outputs/mine.txt", "mine")
        InUse(self.home).close()
        self.assertEqual(mine.read_text(), "mine")
        with self.assertRaisesRegex(DataFolderError, "not empty"):
            move(self.home, self.home)
        self.assertEqual((mine.read_text(), describe(self.home)["path"]), ("mine", str(self.disk)))

    def test_originals_are_not_put_back_over_new_files(self) -> None:
        real = os.rename

        def rename(source, target):
            if Path(target).parent == self.home and Path(source).name == "outputs":  # Nor can the way back finish.
                raise PermissionError("in use")
            real(source, target)

        with mock.patch("tape_deck.data_folder.os.rename", rename), mock.patch("tape_deck.data_folder._arrived", side_effect=PermissionError("gone")):
            with self.assertRaises(DataFolderError):
                move(self.home, self.disk)
        aside = self.home / data_folder.ASIDE
        mine = self.put("outputs/mine.txt", "mine")
        with self.assertRaisesRegex(DataFolderError, "mine|already"):
            InUse(self.home)
        self.assertEqual(mine.read_text(), "mine")
        mine.unlink()
        InUse(self.home).close()
        self.assertTrue(self.song.is_file())
        self.assertFalse(aside.exists())

    @unittest.skipIf(os.name == "nt", "links need a right on Windows")
    def test_a_folder_inside_the_data_is_refused_by_any_name(self) -> None:
        (self.tmp / "link").symlink_to(self.home / "outputs")
        before = self.everything()
        for target in (self.tmp / "link" / "new", self.tmp / "link", self.tmp / "link" / "library" / "a" / "b"):
            with self.subTest(target), self.assertRaisesRegex(DataFolderError, "outside"):
                move(self.home, target)
            self.assertEqual(self.everything(), before)
        (self.tmp / "same").symlink_to(self.home)
        self.assertEqual(move(self.home, self.tmp / "same"), self.home)

    def test_a_copy_that_cannot_be_reached_after_the_switch_is_refused(self) -> None:
        before = self.everything()
        real = os.rename

        def rename(source, target):
            real(source, target)
            if Path(target).parent.name == data_folder.ASIDE and Path(target).name == "outputs":  # As if the target had been inside it.
                real(self.disk / data_folder.INCOMING / "models", self.tmp / "lost")

        with mock.patch("tape_deck.data_folder.os.rename", rename), self.assertRaises(DataFolderError):
            move(self.home, self.disk)
        self.assertEqual(self.everything(), before)
        self.assertEqual(describe(self.home)["path"], str(self.home))

    @unittest.skipIf(os.name == "nt", "links need a right on Windows")
    def test_paths_stored_through_a_link_are_rewritten_too(self) -> None:
        (self.tmp / "way").symlink_to(self.home)
        given = self.tmp / "way"
        self.put("tracks_index.json", json.dumps([{"id": "a", "audio_path": str(given / "outputs/library/song.mp3")}, {"id": "b", "audio_path": str(self.song)}]))
        move(given, self.disk)
        self.assertEqual({t["audio_path"] for t in json.loads((self.disk / "tracks_index.json").read_text())}, {str(self.disk / "outputs/library/song.mp3")})

    def test_a_full_disk_leaves_nothing_behind(self) -> None:
        before, copy = self.everything(), data_folder.copy_file
        for sort in ("target", "home"):
            full: list[bool] = []

            def fill(source: Path, target: Path, advance) -> bytes:
                digest = copy(source, target, advance)
                full.append(True)
                return digest

            def writes(path: Path, payload: object, real=home_move._write_json_atomic) -> None:
                if (full or sort == "home") and path.is_relative_to(self.disk if sort == "target" else self.home):
                    raise OSError(28, "No space left on device")
                real(path, payload)

            with self.subTest(sort), mock.patch.object(data_folder, "copy_file", fill), mock.patch.object(home_move, "_write_json_atomic", writes):
                with self.assertRaisesRegex(DataFolderError, "No space"):
                    move(self.home, self.disk)
            self.assertEqual((self.everything(), self.disk.exists()), (before, False))

    def test_old_leftovers_never_take_new_songs_along(self) -> None:
        with mock.patch("tape_deck.data_folder.shutil.rmtree", side_effect=PermissionError("in use")):
            move(self.home, self.disk)
        self.put("tracks_index.json", "[]")
        fresh = self.put("outputs/library/fresh.mp3", b"new")
        self.assertEqual(move(self.home, self.home), self.home)  # Holds a library, so it is used as it is.
        self.assertEqual(fresh.read_bytes(), b"new")
        self.assertTrue((self.disk / "outputs/library/song.mp3").is_file())

    def test_a_start_during_a_move_says_so(self) -> None:
        use = InUse(self.home)
        self.addCleanup(use.close)
        with use.alone():
            started = subprocess.run([sys.executable, "-m", "tape_deck.worker", "--home", str(self.home)], env=self.env(), capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertEqual((started.returncode, json.loads(started.stdout)["fatal"]["key"]), (1, "data.error.moving"))
        self.assertNotIn("Traceback", started.stderr)

    def test_everything_is_on_the_disk_before_the_switch(self) -> None:
        flushed: list[bool] = []
        with mock.patch("tape_deck.data_folder._flush", side_effect=lambda files: flushed.append((self.home / CHOICE).exists())):
            move(self.home, self.disk)
        self.assertEqual(flushed, [False, False, False, True])  # Copies, rewritten files, renames; the note and the real names.

    def test_a_locked_file_does_not_fail_a_finished_move(self) -> None:
        with mock.patch("tape_deck.data_folder.shutil.rmtree", side_effect=PermissionError("in use")):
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
                mock.patch.object(data_folder.os, "rmdir", lambda path, real=os.rmdir, **more: (os.unlink if os.path.islink(path) else real)(path, **more)):
            move(self.home, self.disk)
        self.assertEqual(os.readlink(self.disk / "models"), str(shared))
        self.assertEqual((shared / "dit/x.safetensors").read_bytes(), b"weights")
        self.assertFalse(os.path.lexists(self.home / "models"))

    def env(self) -> dict[str, str]:
        source = str(Path(data_folder.__file__).resolve().parents[1])
        return {**os.environ, "PYTHONPATH": source, "HOME": str(self.tmp), "USERPROFILE": str(self.tmp), "TAPE_DECK_HOME": str(self.home),
                "TAPE_DECK_TEST_MODE": "fixture", "SLASSGEAR_HOME": str(self.tmp / "slassgear")}

    def test_the_app_and_the_command_line_know_of_each_other(self) -> None:
        self.put(".config/acemusic/service.json", '{"port": 1}')  # Not the engine that may run on this computer.
        run = lambda *args: subprocess.run([sys.executable, "-m", "tape_deck.cli", *map(str, args)], env=self.env(), capture_output=True, text=True)  # noqa: E731
        with subprocess.Popen([sys.executable, "-m", "tape_deck.worker", "--home", str(self.home)], env=self.env(), text=True,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as app:
            app.stdin.write('{"id": 1, "method": "data.get"}\n')
            app.stdin.flush()
            self.assertEqual(json.loads(app.stdout.readline())["result"]["path"], str(self.home))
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
