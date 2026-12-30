"""Jobs that make music: their order, their stages, and the video memory shown next to them."""

from __future__ import annotations

import contextlib
import http.server
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tape_deck import gpu
from tape_deck.client import AceMusicError, AceMusicManager, ProjectPaths, _count_bars
from tape_deck.worker import FIXTURE_SCORE, StudioWorker, _generate_fixture_wav


def _wait_for(condition, timeout: float = 15.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = condition()
        if value:
            return value
        time.sleep(0.01)
    raise AssertionError("timed out")


class JobQueueTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="tape-deck-jobs-")
        self.addCleanup(tmp.cleanup)
        self.worker = StudioWorker(Path(tmp.name), fixture_mode=True)
        self.addCleanup(lambda: _wait_for(lambda: not self.worker._audio_queue))  # Windows deletes no file that is being written.
        self.addCleanup(self.worker.shutdown)

    def send(self, title: str, **params) -> str:
        state = self.worker.handle("track.generate", {"title": title, "prompt": title, "take_count": 1, **params})
        return state["jobs"][0]["id"]

    def job(self, jid: str) -> dict:
        return next(j for j in self.worker.state()["jobs"] if j["id"] == jid)

    def finished(self, jid: str) -> dict:
        return _wait_for(lambda: (j := self.job(jid))["status"] not in ("queued", "running") and j)

    @contextlib.contextmanager
    def held(self):
        """No song is finished in here, however long a call takes: each asks for the engine, which Windows waits 2 s for."""
        go = threading.Event()

        def wait(*args, **kwargs) -> float:
            go.wait()
            return _generate_fixture_wav(*args, **kwargs)

        with mock.patch("tape_deck.worker._generate_fixture_wav", wait):
            try:
                yield
            finally:
                go.set()

    def test_jobs_render_in_the_order_they_were_sent(self) -> None:
        with self.held():
            first = self.send("one", take_count=4)
            second, third = self.send("two"), self.send("three")
            self.assertEqual([self.job(j)["status"] for j in (first, second, third)], ["running", "queued", "queued"])
            self.assertEqual(self.job(second)["progress"]["stage"], "queued")
        self.assertEqual(self.finished(third)["status"], "complete")
        self.assertEqual(self.job(second)["status"], "complete")
        # The takes of one job stay together.
        titles = [t["base_title"] for t in self.worker.state()["tracks"]]
        self.assertEqual(titles, ["three", "two", "one", "one", "one", "one"])

    def test_a_waiting_job_can_be_cancelled_and_the_next_one_goes_on(self) -> None:
        with self.held():
            first = self.send("one", take_count=4)
            second, third = self.send("two"), self.send("three")
            self.worker.handle("job.cancel", {"job_id": second})
            self.assertEqual(self.finished(second)["status"], "cancelled")
            self.assertEqual(self.job(first)["status"], "running")
        self.assertEqual(self.finished(third)["status"], "complete")
        self.assertNotIn("two", [t["base_title"] for t in self.worker.state()["tracks"]])

    def test_a_failed_job_lets_the_next_one_start(self) -> None:
        with mock.patch("tape_deck.worker._generate_fixture_wav", side_effect=RuntimeError("no disk")):
            failed = self.finished(self.send("bad"))
        self.assertEqual((failed["status"], failed["error"]), ("failed", "no disk"))
        self.assertEqual(self.finished(self.send("good"))["status"], "complete")

    def test_waiting_jobs_are_never_dropped_from_the_list(self) -> None:
        with self.held():
            jobs = [self.send(f"song {i}") for i in range(35)]
            listed = {j["id"]: j["status"] for j in self.worker.state()["jobs"]}
            self.assertGreater(len(listed), 30)
            self.assertEqual([listed.get(j) for j in jobs[5:]], ["queued"] * 30)
            for jid in jobs:
                self.worker.handle("job.cancel", {"job_id": jid})

    def test_many_tracks_are_handled_at_once_and_the_others_left_alone(self) -> None:
        self.finished(self.send("many", take_count=4, abc=True))
        tracks = self.worker.state()["tracks"]
        chosen, rest = [t["id"] for t in tracks[:2]], [t["id"] for t in tracks[2:]]

        state = self.worker.handle("track.favoriteMany", {"ids": chosen, "favorite": True})
        self.assertEqual({t["id"] for t in state["tracks"] if t.get("favorite")}, set(chosen))

        with tempfile.TemporaryDirectory(prefix="tape-deck-export-") as folder:
            for files in (2, 4):  # The second time, beside the first copies and not over them.
                result = self.worker.handle("track.exportMany", {"ids": chosen, "dest_dir": folder})
                self.assertEqual(result["exported"], 2)
                self.assertEqual(len(list(Path(folder).iterdir())), files)
        with self.assertRaises(AceMusicError):
            self.worker.handle("track.exportMany", {"ids": chosen, "dest_dir": folder})

        state = self.worker.handle("track.deleteMany", {"ids": chosen})
        self.assertEqual([t["id"] for t in state["tracks"]], rest)
        for track in tracks:
            self.assertEqual(Path(track["audio_path"]).exists(), track["id"] in rest)

    def test_a_file_that_is_gone_or_in_use_does_not_stop_the_others(self) -> None:
        self.finished(self.send("many", take_count=4))
        tracks = self.worker.state()["tracks"]
        ids = [t["id"] for t in tracks]
        Path(tracks[1]["audio_path"]).unlink()
        with tempfile.TemporaryDirectory(prefix="tape-deck-export-") as folder:
            result = self.worker.handle("track.exportMany", {"ids": ids, "dest_dir": folder})
            self.assertEqual((result["exported"], result["failed"]), (3, [tracks[1]["title"]]))
            self.assertEqual(len(list(Path(folder).iterdir())), 3)

        busy, unlink = Path(tracks[2]["audio_path"]), Path.unlink

        def unlink_unless_busy(path: Path, missing_ok: bool = False) -> None:
            if path == busy:
                raise PermissionError("in use")
            unlink(path, missing_ok=missing_ok)

        with mock.patch.object(Path, "unlink", unlink_unless_busy):
            state = self.worker.handle("track.deleteMany", {"ids": ids})
            self.assertEqual(state["failed"], [tracks[2]["title"]])
            self.assertEqual([t["id"] for t in state["tracks"]], [ids[2]])
            with self.assertRaises(AceMusicError):
                self.worker.handle("track.delete", {"id": ids[2]})
        self.assertTrue(busy.exists())
        self.assertEqual(self.worker.handle("track.delete", {"id": ids[2]})["tracks"], [])

    def test_stopping_the_engine_ends_the_songs_that_would_start_it_again(self) -> None:
        with self.held():
            jobs = [self.send("one", take_count=4), self.send("two"), self.send("three")]
            self.worker.handle("setup.serviceStop", {})
        self.assertEqual([self.finished(j)["status"] for j in jobs], ["cancelled"] * 3)

    def test_a_retake_waits_its_turn(self) -> None:
        self.finished(self.send("one"))
        track = self.worker.state()["tracks"][0]
        with self.held():
            first = self.send("long", take_count=4)
            self.worker.handle("track.retake", {"track_id": track["id"], "at_seconds": 1.5})
            retake = self.worker.state()["jobs"][0]
            self.assertEqual((retake["kind"], retake["status"]), ("retake", "queued"))
        self.assertEqual(self.finished(retake["id"])["status"], "complete")
        self.assertEqual(self.job(first)["status"], "complete")

    def stages(self, **params) -> list[str]:
        seen: list[str] = []
        update = self.worker._update_job

        def record(jid: str, **fields) -> None:
            if "progress" in fields:
                seen.append(fields["progress"]["stage"])
            update(jid, **fields)

        with mock.patch.object(self.worker, "_update_job", side_effect=record):
            self.finished(self.send("song", **params))
        return seen

    def test_a_score_stage_only_when_a_score_is_written(self) -> None:
        self.assertEqual([s for s in self.stages() if s != "starting"], ["planning", "render"])
        self.assertIsNone(self.worker.state()["tracks"][0]["score_abc"])
        self.assertEqual([s for s in self.stages(abc=True) if s != "starting"], ["planning", "score", "render"])
        self.assertEqual(self.worker.state()["tracks"][0]["score_abc"], FIXTURE_SCORE)
        self.assertEqual([s for s in self.stages(abc=False) if s != "starting"], ["planning", "render"])


class EngineStatusTests(unittest.TestCase):
    def status(self, host: str) -> dict:
        with tempfile.TemporaryDirectory(prefix="tape-deck-status-") as tmp:
            return AceMusicManager(paths=ProjectPaths.discover(root=Path(tmp)), host=host).service_status()

    def test_an_engine_that_is_stopped_is_found_out_at_once(self) -> None:
        """Windows tries a closed port again for 2 s, and `state` asks at every poll."""
        limits = []

        def connect(address, timeout=None, *args, **kwargs):
            limits.append(timeout)
            raise TimeoutError("timed out")

        with mock.patch("socket.create_connection", connect):
            for host in ("http://127.0.0.1:9", "http://localhost:9", "http://192.0.2.1:9"):
                self.assertFalse(self.status(host)["running"])
        self.assertLess(max(limits[:2]), 0.5)
        self.assertEqual(limits[2], 2.0)  # Another computer may need that long.

    def test_a_busy_engine_may_take_its_time_to_answer(self) -> None:
        class Slow(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                time.sleep(0.6)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"{}")

            def log_message(self, *args) -> None:
                pass

        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Slow) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                self.assertTrue(self.status(f"http://127.0.0.1:{server.server_address[1]}")["running"])
            finally:
                server.shutdown()


class EngineStageTests(unittest.TestCase):
    def test_stages_are_the_ones_the_engine_reports(self) -> None:
        pages = [
            [("status", {}), ("lm_progress", {"stage": "plan"}), ("lm_progress", {"stage": "plan"})],
            [("metadata", {"metadata": {"bpm": 90, "duration": 4}}), ("lm_progress", {"stage": "abc"})],
            [("abc", {"text": "X:1\nK:C\nV: Ins\nC4"}), ("abc", {"text": "X:1\nK:C\nV: Ins\nC4|"})],
            [("abc", {"text": "X:1\nK:C\nV: Ins\nC4|D4"}), ("abc", {"text": "X:1\nK:C\nV: Ins\nC4|D4|"})],
            [("lm_progress", {"stage": "music"}), ("audio", {"end": 96000, "sample_rate": 48000})],
            [("lm_progress", {"stage": "music"}), ("audio", {"end": 192000, "sample_rate": 48000})],
        ]
        answers = []
        seq = 0
        for i, page in enumerate(pages):
            events = []
            for name, more in page:
                seq += 1
                events.append({"event": name, "seq": seq, **more})
            answers.append({"events": events, "status": "complete" if i == len(pages) - 1 else "running"})
        got: list[dict] = []
        with tempfile.TemporaryDirectory(prefix="tape-deck-stage-") as tmp:
            manager = AceMusicManager(paths=ProjectPaths.discover(root=Path(tmp)))
            with (
                mock.patch.object(manager, "_http_json", side_effect=answers),
                mock.patch.object(manager, "_http_bytes", return_value=b"RIFF"),
                mock.patch("tape_deck.client.time.sleep"),
            ):
                manager._poll_and_download_session("s", Path(tmp) / "a.wav", audio_format="wav", event_cb=got.append)
        self.assertEqual(
            [(e["stage"], e.get("bars"), e.get("rendered_seconds")) for e in got],
            [
                ("planning", None, None),
                ("score", 0, None),
                ("plan", None, None),
                ("score", 1, None),
                ("score", 2, None),
                ("render", None, None),
                ("audio", None, 2.0),
                ("audio", None, 4.0),
            ],
        )

    def test_bars_are_counted_per_voice(self) -> None:
        self.assertEqual(_count_bars(FIXTURE_SCORE), 4)
        self.assertEqual(_count_bars("X:1\nK:C\n|: C4 | D4 :|"), 3)
        self.assertEqual(_count_bars(""), 0)


class GpuMemoryTests(unittest.TestCase):
    def read(self, **result):
        done = subprocess.CompletedProcess([], result.pop("code", 0), stdout=result.pop("out", ""), stderr="")
        with mock.patch.object(gpu.shutil, "which", return_value="nvidia-smi"):
            with mock.patch.object(gpu.subprocess, "run", return_value=done, **result):
                return gpu.read_gpu_memory()

    def test_reads_every_card_and_skips_what_it_cannot_read(self) -> None:
        self.assertEqual(
            self.read(out="GeForce RTX 4070, 1988, 12282\nOld card, [N/A], [N/A]\n"),
            [{"name": "GeForce RTX 4070", "used_mib": 1988, "total_mib": 12282}],
        )

    def test_failures_are_quiet(self) -> None:
        self.assertEqual(self.read(code=9), [])
        self.assertEqual(self.read(side_effect=subprocess.TimeoutExpired("nvidia-smi", 4)), [])
        with mock.patch.object(gpu.shutil, "which", return_value=None):
            self.assertIsNone(gpu.read_gpu_memory())

    def test_state_does_not_wait_for_the_measurement(self) -> None:
        release = threading.Event()
        self.addCleanup(release.set)
        with tempfile.TemporaryDirectory(prefix="tape-deck-gpu-") as tmp:
            worker = StudioWorker(Path(tmp), fixture_mode=True)
            worker.fixture_mode = False
            card = {"name": "GPU", "used_mib": 1, "total_mib": 2}

            def slow():
                release.wait(10)
                return [card]

            with mock.patch("tape_deck.worker.read_gpu_memory", side_effect=slow) as probe:
                self.assertEqual(worker._gpu_memory_now(), [])
                self.assertEqual(worker._gpu_memory_now(), [])
                release.set()
                _wait_for(lambda: worker._gpu_memory_now() == [card])
                self.assertEqual(probe.call_count, 1)


if __name__ == "__main__":
    unittest.main()
