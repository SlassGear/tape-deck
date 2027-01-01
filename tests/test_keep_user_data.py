"""Songs, stems, settings and named output files are only replaced or deleted when the user asks for exactly that."""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tape_deck import cli, data_folder, kit_store
from tape_deck import worker as worker_module
from tape_deck.client import AceMusicError, AceMusicManager, ProjectPaths
from tape_deck.data_folder import DataFolderError
from tape_deck.worker import StudioWorker


class HomeTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="tape-deck-keep-")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.home = self.tmp / "home"
        self.index = self.home / "tracks_index.json"
        self.songs = [self.put(f"outputs/tracks/{name}.wav", name) for name in ("a", "b")]
        self.put("tracks_index.json", json.dumps([self.row(song) for song in self.songs]))

    def put(self, name: str, text: str) -> Path:
        path = self.home / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def row(self, song: Path) -> dict:
        return {"id": song.stem, "title": song.stem, "audio_path": str(song), "session_id": "s"}

    def worker(self) -> StudioWorker:
        worker = StudioWorker(home_dir=self.home, fixture_mode=True)
        self.addCleanup(worker.shutdown)
        return worker

    def ids(self, worker: StudioWorker) -> list[str]:
        return [track["id"] for track in worker.state()["tracks"]]


class StoredFileTests(HomeTests):
    def test_a_song_whose_disk_is_away_stays(self) -> None:
        self.songs[0].rename(self.tmp / "away.wav")
        worker = self.worker()
        worker.handle("track.favorite", {"id": "b"})  # Writes the list.
        self.assertEqual(self.ids(worker), ["a", "b"])
        self.assertEqual([t.get("missing", False) for t in worker.state()["tracks"]], [True, False])
        self.assertEqual([row["id"] for row in json.loads(self.index.read_text())], ["a", "b"])
        self.assertNotIn("missing", self.index.read_text())
        (self.tmp / "away.wav").rename(self.songs[0])
        self.assertEqual([t.get("missing", False) for t in worker.state()["tracks"]], [False, False])

    def test_a_damaged_file_is_kept_under_another_name(self) -> None:
        for name, damaged in (
            ("tracks_index.json", "[{"), ("tracks_index.json", ""), ("tracks_index.json", '{"a": 1}'),
            ("studio_settings.json", '{"port": 1'), ("custom_presets.json", "null"),
        ):
            with self.subTest(name, damaged=damaged):
                file = self.put(name, damaged)
                worker = self.worker()
                (kept,) = worker.state()["set_aside"]
                self.assertEqual((Path(kept).parent, Path(kept).read_text()), (self.home, damaged))
                worker._save_settings()
                worker._save_tracks()
                worker._save_custom_presets()
                self.assertEqual(Path(kept).read_text(), damaged)
                self.assertTrue(file.is_file())

    def test_a_damaged_row_does_not_take_the_others_along(self) -> None:
        text = json.dumps([self.row(self.songs[0]), 5, {"title": "no file"}, self.row(self.songs[1])])
        self.put("tracks_index.json", text)
        worker = self.worker()
        self.assertEqual(self.ids(worker), ["a", "b"])
        self.assertEqual(Path(worker.state()["set_aside"][0]).read_text(), text)
        self.assertEqual([row["id"] for row in json.loads(self.index.read_text())], ["a", "b"])  # Also after a crash.

    @unittest.skipIf(os.name == "nt" or hasattr(os, "geteuid") and os.geteuid() == 0, "needs a file that refuses to be read")
    def test_a_file_that_cannot_be_read_is_not_an_empty_one(self) -> None:
        for name in ("tracks_index.json", "studio_settings.json", "custom_presets.json"):
            with self.subTest(name):
                file = self.put(name, "[]" if name != "studio_settings.json" else "{}")
                file.chmod(0)
                try:
                    with self.assertRaises(DataFolderError) as caught:
                        self.worker()
                    self.assertEqual((caught.exception.key, caught.exception.values), ("data.error.unreadable", {"file": str(file)}))
                    env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "TAPE_DECK_TEST_MODE": "fixture", "HOME": str(self.tmp)}
                    run = subprocess.run([sys.executable, "-m", "tape_deck.worker", "--home", str(self.home)], input="", capture_output=True, text=True, timeout=60, env=env)
                    self.assertEqual(json.loads(run.stdout)["fatal"]["key"], "data.error.unreadable")  # The app shows it and can try again.
                finally:
                    file.chmod(0o600)


class StemTests(HomeTests):
    def setUp(self) -> None:
        super().setUp()
        self.app = self.worker()
        self.stems = self.home / "outputs" / "stems" / "a"
        self.separate()
        (self.stems / "my notes.txt").write_text("mine")
        (self.stems / "drums.wav").write_bytes(b"edited by the user")

    def separate(self, model: str = "htdemucs") -> dict:
        return self.app.handle("stems.separate", {"track_id": "a", "model": model, "again": True})

    def test_separating_again_keeps_the_set_before(self) -> None:
        result = self.separate("htdemucs-6s")
        self.assertTrue(all(Path(stem["audio_path"]).is_file() for stem in result["stems"]))
        self.assertFalse((self.stems / "my notes.txt").exists())
        former = self.stems.with_name("a.old")
        self.assertEqual((former / "drums.wav").read_bytes(), b"edited by the user")
        self.assertEqual((former / "my notes.txt").read_text(), "mine")

    def test_a_set_that_is_in_use_stays_whole(self) -> None:
        before = {path.name: path.read_bytes() for path in self.stems.iterdir()}
        rename = Path.rename

        def refuse(path: Path, target: Path) -> Path:
            if path == self.stems:
                raise PermissionError("in use")
            return rename(path, target)

        with mock.patch.object(Path, "rename", refuse), self.assertRaisesRegex(AceMusicError, "a.old"):
            self.separate()
        self.assertEqual({path.name: path.read_bytes() for path in self.stems.iterdir()}, before)
        self.assertTrue((self.stems.with_name("a.old") / "vocals.wav").is_file())

    def test_deleting_a_song_deletes_its_stems_and_nothing_else(self) -> None:
        self.separate()
        other = self.stems.with_name("a.older")
        other.mkdir()
        (other / "drums.wav").write_bytes(b"mine")
        self.app.handle("track.delete", {"id": "a"})
        left = {str(path.relative_to(self.stems.parent)) for path in self.stems.parent.rglob("*") if path.is_file()}
        self.assertEqual(left, {os.path.join("a.old", "my notes.txt"), os.path.join("a.older", "drums.wav")})
        self.assertFalse(self.stems.exists())


class FinishedTakeTests(HomeTests):
    def test_a_take_that_was_finished_when_the_job_was_cancelled_stays(self) -> None:
        for method, params in (
            ("track.generate", {"title": "new", "prompt": "new"}),
            ("track.retake", {"track_id": "a", "at_seconds": 1.0}),
            ("track.replaceSection", {"track_id": "a", "start_seconds": 0.5, "end_seconds": 1.0}),
            ("track.rerender", {"track_id": "a", "strength": 0.4}),
        ):
            with self.subTest(method):
                worker = self.worker()
                worker_module._generate_fixture_wav(self.songs[0], duration=2.0)
                made: list[Path] = []
                with contextlib.ExitStack() as patches:
                    for name in ("_generate_fixture_wav", "_generate_fixture_retake_wav", "_generate_fixture_section_wav"):
                        def then_cancel(*args, real=getattr(worker_module, name), **kwargs):
                            result = real(*args, **kwargs)
                            made.append(next((a for a in args if isinstance(a, Path) and a != self.songs[0]), None) or kwargs["dest"])
                            for event in worker._cancel_events.values():
                                event.set()
                            return result

                        patches.enter_context(mock.patch.object(worker_module, name, then_cancel))
                    worker.handle(method, {"take_count": 1, **params})
                    until = time.monotonic() + 20
                    while worker.state()["busy"]:
                        self.assertLess(time.monotonic(), until)
                        time.sleep(0.02)
                state = worker.state()
                self.assertEqual(state["jobs"][0]["status"], "cancelled")
                self.assertTrue(made[-1].is_file())
                self.assertIn(str(made[-1]), [track["audio_path"] for track in state["tracks"]])


class PlaceTests(HomeTests):
    def test_a_model_that_is_replaced_stays_beside_the_new_one(self) -> None:
        mine, new = self.put("models/htdemucs.safetensors", "my own"), self.put("new", "fetched model")
        kit_store.place(new, mine)
        self.assertEqual(mine.read_text(), "fetched model")
        self.assertEqual(mine.with_name("htdemucs.safetensors.old").read_text(), "my own")
        mine.unlink()  # It is one file with `new`.
        mine.write_text("another of mine")
        kit_store.place(new, mine)
        self.assertEqual(mine.with_name("htdemucs.safetensors.old-2").read_text(), "another of mine")
        self.assertEqual(len(list(mine.parent.glob("*.safetensors"))), 1)  # The engine reads all of those.

    def test_it_is_back_in_place_when_the_new_one_cannot_be(self) -> None:
        mine, new = self.put("models/x.safetensors", "my own"), self.put("new", "fetched model")
        with mock.patch.object(data_folder.os, "replace", side_effect=PermissionError("in use")), self.assertRaises(PermissionError):
            kit_store.place(new, mine)
        self.assertEqual([path.name for path in mine.parent.iterdir()], ["x.safetensors"])
        self.assertEqual(mine.read_text(), "my own")


class NamedOutputTests(HomeTests):
    """`-o` and the default name of a video never replace a file unasked, and say so before the work starts."""

    def run_cli(self, *args: str) -> tuple[int, str]:
        err = io.StringIO()
        with (
            mock.patch.dict(os.environ, {"TAPE_DECK_HOME": str(self.home)}), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err),
            mock.patch.object(AceMusicManager, "ensure_ready", side_effect=AceMusicError("work started")),
            mock.patch.object(AceMusicManager, "transcribe_audio_to_abc", return_value={"abc": "X:1\nK:C\nC"}),
            mock.patch.object(AceMusicManager, "start_stems"),
            mock.patch.object(AceMusicManager, "get_stems", return_value={"status": "complete", "stems": ["drums", "bass"]}),
            mock.patch.object(AceMusicManager, "download_stem", side_effect=AceMusicError("work started")),
            mock.patch("tape_deck.video_export.export_track_mp4", side_effect=AceMusicError("work started")),
            mock.patch("tape_deck.nes_synth.render_abc_to_nes_2a03", side_effect=AceMusicError("work started")),
        ):
            return cli.main(list(args)), err.getvalue()

    def test_existing_files_are_refused(self) -> None:
        song, abc = str(self.songs[0]), str(self.put("in.abc", "X:1\nT:x\nM:4/4\nL:1/4\nK:C\nV:1\nC D E F|\n"))
        manifest = self.put("batch.json", json.dumps({"tracks": [{"id": "one", "prompt": "x", "filename": "mine.mp3"}]}))
        for args, there in (
            (["gen", "x", "-o", "mine.mp3"], "mine.mp3"),
            (["gen", "x", "-o", "mine.mp3"], "mine.abc"),
            (["gen", "x", "-o", "mine", "-f", "ogg"], "mine.ogg"),
            (["musician", "gen", "--preset", "01-8bit-virtuoso", "-o", "mine.mp3"], "mine.mp3"),
            (["musician", "gen", "--preset", "01-8bit-virtuoso", "--takes", "2", "-o", "mine.mp3"], "mine_takeB.mp3"),
            (["musician", "skeleton", "--preset", "01-8bit-virtuoso", "-o", "mine.abc"], "mine.abc"),
            (["sfx", "boom", "--takes", "2", "-o", "mine.wav"], "mine_v2.wav"),
            (["retake", "s", "--at", "1", "-o", "mine.mp3"], "mine.mp3"),
            (["replace", "s", "--from", "1", "--to", "2", "-o", "mine.mp3"], "mine.meta.json"),
            (["rerender", "s", "-o", "mine.mp3"], "mine.mp3"),
            (["cover", song, "x", "-o", "mine.mp3"], "mine.mp3"),
            (["stems", "s", "--model", "htdemucs", "-o", "."], "bass.wav"),
            (["score", "to-instrumental", abc, "-o", "mine.abc"], "mine.abc"),
            (["nes-render", abc, "-o", "mine.wav"], "mine.wav"),
            (["export-mp4", song, "-o", "mine.mp4"], "mine.mp4"),
            (["export-mp4", song], str(self.songs[0].with_suffix(".mp4"))),
            (["batch", str(manifest), "--out-dir", "."], "mine.mp3"),
        ):
            with self.subTest(" ".join(args), there=there), tempfile.TemporaryDirectory(prefix="tape-deck-out-") as folder:
                file = Path(folder) / there
                file.write_text("mine")
                args = [str(Path(folder) / arg) if before in ("-o", "--out-dir") else arg for before, arg in zip(["", *args], args)]
                code, said = self.run_cli(*args)
                self.assertEqual(code, 1, said)
                self.assertRegex(said, "already exists.*--force")
                self.assertEqual(file.read_text(), "mine")
                code, said = self.run_cli(*args, "--force")
                self.assertNotIn("already exists", said)
                file.unlink(missing_ok=True)

    def test_two_runs_in_one_second_make_two_files(self) -> None:
        args = cli.build_parser().parse_args(["gen", "x"])
        files = lambda path: cli._song_files(path, "mp3")  # noqa: E731
        first = cli._free_output(args, self.home / "20270101_000000_x.mp3", files)
        first.write_text("song")
        self.assertEqual(cli._free_output(args, first, files).name, "20270101_000000_x_2.mp3")


if __name__ == "__main__":
    unittest.main()
