"""Songs, stems, settings and named output files are only replaced or deleted when the user asks for exactly that."""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tape_deck import cli, data_folder, kit_cli, kit_store, qa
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
        self.assertEqual([row["id"] for row in json.loads(self.index.read_text(encoding="utf-8"))], ["a", "b"])
        self.assertNotIn("missing", self.index.read_text(encoding="utf-8"))
        (self.tmp / "away.wav").rename(self.songs[0])
        with mock.patch.object(worker_module.os.path, "isfile", side_effect=AssertionError("a share that is away stalls this")):
            self.assertEqual([t.get("missing", False) for t in worker.state()["tracks"]], [True, False])
        worker._missing_looked_at -= 30
        worker.state()
        deadline = time.monotonic() + 10
        while any(t.get("missing") for t in worker.state()["tracks"]):
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.01)

    def test_looking_for_missing_songs_does_not_hold_up_the_state(self) -> None:
        self.songs[0].unlink()
        worker, looks, go, real = self.worker(), [], threading.Event(), os.path.isfile
        worker._missing_looked_at -= 30

        def slow(path) -> bool:
            if str(path) == str(self.songs[0]):
                looks.append(path)
                go.wait(10)
            return real(path)

        with mock.patch.object(worker_module.os.path, "isfile", side_effect=slow):
            began = time.monotonic()
            for _ in range(3):
                worker.state()
            self.assertLess(time.monotonic() - began, 8)
            go.set()
            while worker._missing_looking:
                time.sleep(0.01)
            worker.state()
        self.assertEqual(len(looks), 1)

    def test_a_song_that_cannot_be_scored_keeps_its_score(self) -> None:
        self.put("tracks_index.json", json.dumps([{**self.row(self.songs[0]), "qa": {"total_score": 91}}]))
        self.songs[0].unlink()
        worker = self.worker()
        worker.fixture_mode = False  # Which would make up a score.
        self.addCleanup(setattr, worker, "fixture_mode", True)
        with mock.patch.object(worker, "state", return_value={}):
            worker.handle("track.evaluateQa", {"id": "a"})
        self.assertEqual(json.loads(self.index.read_text(encoding="utf-8"))[0]["qa"], {"total_score": 91})

    def test_a_damaged_file_is_kept_under_another_name(self) -> None:
        for name, damaged in (
            ("tracks_index.json", "[{"), ("tracks_index.json", ""), ("tracks_index.json", '{"a": 1}'),
            ("studio_settings.json", '{"port": 1'), ("custom_presets.json", "null"),
        ):
            with self.subTest(name, damaged=damaged):
                before = {str(path) for path in self.home.iterdir()}
                file = self.put(name, damaged)
                worker = self.worker()
                (kept,) = set(worker.state()["set_aside"]) - before
                self.assertEqual((Path(kept).parent, Path(kept).read_text(encoding="utf-8")), (self.home, damaged))
                worker._save_settings()
                worker._save_tracks()
                worker._save_custom_presets()
                self.assertEqual(Path(kept).read_text(encoding="utf-8"), damaged)
                self.assertTrue(file.is_file())

    def test_a_damaged_row_does_not_take_the_others_along(self) -> None:
        text = json.dumps([self.row(self.songs[0]), 5, {"title": "no file"}, self.row(self.songs[1])])
        self.put("tracks_index.json", text)
        worker = self.worker()
        self.assertEqual(self.ids(worker), ["a", "b"])
        self.assertEqual(Path(worker.state()["set_aside"][0]).read_text(encoding="utf-8"), text)
        self.assertEqual([row["id"] for row in json.loads(self.index.read_text(encoding="utf-8"))], ["a", "b"])  # Also after a crash.

    def test_a_full_disk_does_not_lose_the_list(self) -> None:
        for name, rows in (("tracks_index.json", [self.row(self.songs[0]), 5]), ("custom_presets.json", [{"id": "p", "composition": {}}, 5])):
            with self.subTest(name):
                file = self.put(name, json.dumps(rows))
                with mock.patch.object(worker_module, "_write_json_atomic", side_effect=OSError(28, "No space left on device")), self.assertRaises(DataFolderError) as caught:
                    self.worker()
                self.assertEqual(caught.exception.key, "data.error.unreadable")
                self.assertEqual(json.loads(file.read_text(encoding="utf-8")), rows)
                self.assertEqual(list(self.home.glob(f"{name}.*")), [])
                worker = self.worker()
                self.assertEqual(len(worker.tracks if name == "tracks_index.json" else worker.custom_presets), 1)
                self.assertEqual(json.loads((self.home / f"{name}.old").read_text(encoding="utf-8")), rows)

    def test_damaged_files_are_named_until_the_user_has_seen_them(self) -> None:
        self.put("tracks_index.json", "[{")
        kept = str(self.home / "tracks_index.json.old")
        self.assertEqual(self.worker().state()["set_aside"], [kept])
        worker = self.worker()
        self.assertEqual(worker.state()["set_aside"], [kept])
        self.assertEqual(worker.handle("files.setAsideSeen", {})["set_aside"], [])
        self.assertEqual(self.worker().state()["set_aside"], [])
        Path(kept).unlink()
        self.put("tracks_index.json", "[[")  # Another one under the same name.
        self.assertEqual(self.worker().state()["set_aside"], [kept])
        self.assertEqual(self.worker().state()["set_aside"], [kept])

    def test_a_byte_order_mark_is_no_damage(self) -> None:
        self.put("tracks_index.json", "\ufeff" + self.index.read_text(encoding="utf-8"))
        self.put("studio_settings.json", '\ufeff{"models_dir": "/some/where", "port": 1234}')
        worker = self.worker()
        self.assertEqual((self.ids(worker), worker.settings["port"], worker.state()["set_aside"]), (["a", "b"], 1234, []))
        self.assertEqual(kit_cli.saved_models_dir(self.home), Path("/some/where"))
        self.put("studio_settings.json", '\ufeff{"port": 1234}')
        kit_cli._save_models_dir(self.home, self.tmp / "models")
        self.assertEqual(json.loads((self.home / "studio_settings.json").read_text(encoding="utf-8"))["port"], 1234)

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
        self.assertEqual((former / "my notes.txt").read_text(encoding="utf-8"), "mine")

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
        self.assertEqual(mine.read_text(encoding="utf-8"), "fetched model")
        self.assertEqual(mine.with_name("htdemucs.safetensors.old").read_text(encoding="utf-8"), "my own")
        mine.unlink()  # It is one file with `new`.
        mine.write_text("another of mine")
        kit_store.place(new, mine)
        self.assertEqual(mine.with_name("htdemucs.safetensors.old-2").read_text(encoding="utf-8"), "another of mine")
        self.assertEqual(len(list(mine.parent.glob("*.safetensors"))), 1)  # The engine reads all of those.

    def test_it_is_back_in_place_when_the_new_one_cannot_be(self) -> None:
        mine, new = self.put("models/x.safetensors", "my own"), self.put("new", "fetched model")
        with mock.patch.object(data_folder.os, "replace", side_effect=PermissionError("in use")), self.assertRaises(PermissionError):
            kit_store.place(new, mine)
        self.assertEqual([path.name for path in mine.parent.iterdir()], ["x.safetensors"])
        self.assertEqual(mine.read_text(encoding="utf-8"), "my own")


class NamedOutputTests(HomeTests):
    """`-o` and the default name of a video never replace a file unasked, and say so before the work starts."""

    def run_cli(self, *args: str) -> tuple[int, str]:
        err = io.StringIO()
        with (
            mock.patch.dict(os.environ, {"TAPE_DECK_HOME": str(self.home)}), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err),
            mock.patch.object(AceMusicManager, "ensure_ready", side_effect=AceMusicError("work started")),
            mock.patch.object(AceMusicManager, "transcribe_audio_to_abc", return_value={"abc": "X:1\nK:C\nC"}),
            mock.patch.object(AceMusicManager, "start_stems") as self.separate,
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
            (["musician", "qa", "--report", "report.md"], "report.md"),
        ):
            with self.subTest(" ".join(args), there=there), tempfile.TemporaryDirectory(prefix="tape-deck-out-") as folder:
                file = Path(folder) / there
                file.write_text("mine")
                args = [str(Path(folder) / arg) if before in ("-o", "--out-dir", "--report") else arg for before, arg in zip(["", *args], args)]
                code, said = self.run_cli(*args)
                self.assertEqual(code, 1, said)
                self.assertRegex(said, "already exists.*--force")
                self.separate.assert_not_called()
                self.assertEqual(file.read_text(encoding="utf-8"), "mine")
                code, said = self.run_cli(*args, "--force")
                self.assertNotIn("already exists", said)
                file.unlink(missing_ok=True)

    def rendered(self, text: str = "new"):
        def generate(_manager, **options):
            options["output_path"].write_text(text * 1000)
            return SimpleNamespace(to_dict=lambda: {"session_id": text}, output_path=options["output_path"])

        return mock.patch.multiple(AceMusicManager, ensure_ready=mock.DEFAULT, generate=generate)

    def batch(self, *args: str) -> str:
        err = io.StringIO()
        with mock.patch.dict(os.environ, {"TAPE_DECK_HOME": str(self.home)}), contextlib.redirect_stderr(err), self.rendered():
            self.assertEqual(cli.main(["batch", *args]), 0, err.getvalue())
        return err.getvalue()

    def test_a_batch_keeps_what_earlier_ones_listed(self) -> None:
        manifest = str(self.put("batch.json", json.dumps({"tracks": [{"id": name, "prompt": "x", "genre_key": name} for name in "ab"]})))
        out = self.tmp / "out"
        results = out / "manifest_results.json"
        listed = lambda: [row["id"] for row in json.loads(results.read_text(encoding="utf-8"))["tracks"]]  # noqa: E731
        for name in "ab":
            self.batch(manifest, "--only-genre", name, "--out-dir", str(out))
        self.assertEqual(listed(), ["a", "b"])
        self.batch(manifest, "--only-genre", "a", "--out-dir", str(out), "--force")
        self.assertEqual(listed(), ["a", "b"])
        results.write_text("{")
        self.assertIn("manifest_results.json.old", self.batch(manifest, "--skip-existing", "--out-dir", str(out)))
        self.assertEqual(((out / "manifest_results.json.old").read_text(encoding="utf-8"), listed()), ("{", ["a", "b"]))

    def test_an_edited_showcase_list_stays(self) -> None:
        mine = self.put("configs/showcase_8genres.json", '{"tracks": []}')
        self.batch("showcase", "--out-dir", str(self.tmp / "out"))
        self.assertEqual(mine.read_text(encoding="utf-8"), '{"tracks": []}')

    def test_samples_that_make_way_stay_beside_the_new_ones(self) -> None:
        pid = "01-8bit-virtuoso"
        for name in (f"{pid}.mp3", f"{pid}.meta.json"):
            self.put(f"samples/{name}", "mine")
        for skip in (False, True):  # It makes one again that does not fit, too.
            with mock.patch.dict(os.environ, {"TAPE_DECK_HOME": str(self.home)}), self.rendered(), mock.patch.object(qa, "evaluate_track", side_effect=InterruptedError):
                with self.assertRaises(InterruptedError):
                    qa.run_musician_qa_suite(AceMusicManager(ProjectPaths.discover()), self.home / "samples", preset_ids=[pid], skip_existing=skip)
        self.assertEqual((self.home / f"samples/{pid}.mp3.old").read_text(encoding="utf-8"), "mine")
        self.assertEqual((self.home / f"samples/{pid}.meta.json.old").read_text(encoding="utf-8"), "mine")
        self.assertEqual((self.home / f"samples/{pid}.mp3.old-2").read_text(encoding="utf-8"), "new" * 1000)

    def qa_run(self, *ids: str, generate=None) -> dict:
        score = lambda preset, _audio, _meta: {"id": preset["id"], "total_score": 91, "passed": True}  # noqa: E731
        with mock.patch.dict(os.environ, {"TAPE_DECK_HOME": str(self.home)}), self.rendered(), mock.patch.object(qa, "evaluate_track", side_effect=score):
            with mock.patch.object(AceMusicManager, "generate", generate) if generate else contextlib.nullcontext():
                return qa.run_musician_qa_suite(
                    AceMusicManager(ProjectPaths.discover()), self.home / "samples", preset_ids=list(ids), skip_existing=False, include_ablations=False)

    def test_samples_are_back_in_place_when_no_new_one_is_made(self) -> None:
        pid = "01-8bit-virtuoso"
        files = {self.put(f"samples/{pid}{ending}", "mine") for ending in (".mp3", ".meta.json")}

        def half(_manager, **options):
            options["output_path"].write_text("half")
            raise KeyboardInterrupt

        for stop in (KeyboardInterrupt, AceMusicError("no engine")):
            with self.assertRaises((KeyboardInterrupt, AceMusicError)):
                self.qa_run(pid, generate=mock.Mock(side_effect=stop))
            self.assertEqual(set((self.home / "samples").iterdir()), files)
            self.assertEqual({file.read_text(encoding="utf-8") for file in files}, {"mine"})
        with self.assertRaises(KeyboardInterrupt):
            self.qa_run(pid, generate=half)
        self.assertEqual(
            {path.name: path.read_text(encoding="utf-8") for path in (self.home / "samples").iterdir()},
            {f"{pid}.mp3": "half", f"{pid}.mp3.old": "mine", f"{pid}.meta.json.old": "mine"})  # Details beside the half would make it pass for whole.

    def test_a_qa_run_keeps_the_scores_it_did_not_touch(self) -> None:
        one, other = "01-8bit-virtuoso", "08-lofi-tokyo-rain"
        results = self.put("samples/qa_results.json", json.dumps({
            "presets": [{"id": other, "total_score": 95, "passed": True}, {"id": one, "total_score": 50, "passed": False}],
            "ablations": [{"id": "axis", "score": 92, "passed": True}]}))
        self.assertEqual(self.qa_run(one)["preset_count"], 1)
        stored = json.loads(results.read_text(encoding="utf-8"))
        self.assertEqual([(row["id"], row["total_score"]) for row in stored["presets"]], [(other, 95), (one, 91)])
        self.assertEqual((stored["preset_count"], stored["ablation_count"]), (2, 1))
        for damaged in ("{", '{"presets": [5]}', "[]"):
            results.write_text(damaged)
            self.qa_run(one)
            kept = max(results.parent.glob("qa_results.json.old*"), key=lambda path: path.stat().st_mtime_ns)
            self.assertEqual((kept.read_text(encoding="utf-8"), [row["id"] for row in json.loads(results.read_text(encoding="utf-8"))["presets"]]), (damaged, [one]))

    def test_two_runs_in_one_second_make_two_files(self) -> None:
        args = cli.build_parser().parse_args(["gen", "x"])
        files = lambda path: cli._song_files(path, "mp3")  # noqa: E731
        first = cli._free_output(args, self.home / "20270101_000000_x.mp3", files)
        first.write_text("song")
        self.assertEqual(cli._free_output(args, first, files).name, "20270101_000000_x_2.mp3")


if __name__ == "__main__":
    unittest.main()
