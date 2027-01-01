"""What the worker does while another version takes the place of the app."""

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

from tape_deck.client import EngineBusy
from tape_deck.data_folder import DataFolderError, InUse
from tape_deck.kit_service import METHODS
from tape_deck.worker import StudioWorker

ROOT = Path(__file__).resolve().parents[1]


class UpdateTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="tape-deck-update-")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "home"
        self.worker = StudioWorker(self.home, fixture_mode=True)
        self.addCleanup(self.worker.shutdown)

    def test_running_work_keeps_the_update_waiting(self) -> None:
        worker = self.worker
        job, _cancel = worker._create_job("generate", "A song")
        for status in ("running", "queued"):
            worker._update_job(job["id"], status=status)
            self.assertEqual(worker.prepare_update(), {"busy": True}, status)
        worker._create_job("generate", "Another song")  # Work goes on while the update waits.
        for row in worker.jobs:
            row["status"] = "complete"

        worker.begin_kit_call(7)  # A download of a component.
        self.assertEqual(worker.prepare_update(), {"busy": True})
        with mock.patch("tape_deck.kit_store.kit"):
            worker.kit_service.call(7, "mirrors.get", {}, lambda _step: None)

        entered, leave = threading.Event(), threading.Event()
        with mock.patch.object(worker.library, "refresh", side_effect=lambda **_k: entered.set() or leave.wait(20)):
            call = threading.Thread(target=worker.handle, args=("library.refresh", {}))
            call.start()  # Has no job.
            entered.wait(20)
            try:
                self.assertEqual(worker.prepare_update(), {"busy": True})
            finally:
                leave.set()
                call.join()
        worker._moving = True
        self.assertEqual(worker.prepare_update(), {"busy": True})
        worker._moving = False
        self.assertEqual(worker.prepare_update(), {"busy": False})

    def test_a_command_in_a_terminal_keeps_the_update_waiting(self) -> None:
        self.worker.in_use = InUse(self.home)
        self.addCleanup(self.worker.in_use.close)
        self.assertEqual(self.worker.prepare_update(), {"busy": False})
        command = InUse(self.home)
        self.assertEqual(self.worker.prepare_update(), {"busy": True})
        command.close()
        self.assertEqual(self.worker.prepare_update(), {"busy": False})

    def test_the_engine_is_installed_once_at_a_time(self) -> None:
        worker = self.worker
        for kind in ("deploy", "runtime", "service"):
            job, _cancel = worker._create_job(kind, "Running")
            for method in ("setup.runtime", "setup.deploy"):
                with self.assertRaises(EngineBusy):
                    worker.handle(method, {})
            worker._update_job(job["id"], status="complete")

    def test_nothing_new_starts_until_the_update_is_given_up(self) -> None:
        worker = self.worker
        self.assertEqual(worker.prepare_update(), {"busy": False})
        for method, params in (("setup.set", {"port": 1}), ("track.generate", {"title": "x", "prompt": "x"}), ("data.move", {"path": str(self.home.parent / "disk")})):
            with self.subTest(method), self.assertRaises(DataFolderError) as caught:
                worker.handle(method, params)
            self.assertEqual(caught.exception.key, "data.error.updating")
        self.assertFalse(worker.begin_kit_call(1))
        self.assertFalse(worker.kit_service.active)
        self.assertEqual(worker.state()["jobs"], [])  # The page still reads the state.
        self.assertEqual(worker.prepare_update(), {"busy": False})  # Asked twice.

        worker.resume_after_update()
        self.assertEqual(worker.handle("setup.set", {"port": 24001})["settings"]["port"], 24001)
        self.assertTrue(worker.begin_kit_call(1))

    def test_the_engine_that_the_app_started_ends_with_the_worker(self) -> None:
        worker = self.worker
        worker.fixture_mode = False
        with mock.patch.object(worker.manager, "cleanup_owned_service") as stop:
            self.assertEqual(worker.prepare_update(), {"busy": False})
            stop.assert_not_called()  # Cancelled, it goes on.
            worker.shutdown()
        stop.assert_called_once_with()
        worker.fixture_mode = True

    def test_over_the_pipe(self) -> None:
        env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONUTF8": "1", "TAPE_DECK_TEST_MODE": "fixture", "HOME": str(self.home.parent), "USERPROFILE": str(self.home.parent), "SLASSGEAR_HOME": str(self.home.parent / "slassgear")}
        calls = [
            ("update.prepare", {}), ("setup.set", {"port": 24002}), ("kit.call", {"method": "mirrors.get"}),
            ("update.resume", {}), ("data.get", {}), ("shutdown", {}),
        ]
        lines = "".join(json.dumps({"id": number, "method": method, "params": params}) + "\n" for number, (method, params) in enumerate(calls))
        done = subprocess.run(
            [sys.executable, "-m", "tape_deck.worker", "--home", str(self.home.parent / "other")],
            input=lines, env=env, capture_output=True, encoding="utf-8", timeout=60, check=True,
        )
        answers = [json.loads(line) for line in done.stdout.splitlines()]
        self.assertEqual(answers[0]["result"], {"busy": False})
        self.assertEqual(answers[1]["key"], "data.error.updating")
        self.assertIn("being updated", answers[2]["result"]["problem"]["detail"])
        self.assertEqual(answers[3]["result"], {"ok": True})
        self.assertIn("path", answers[4]["result"])

    def test_the_page_cannot_ask_for_the_release_record(self) -> None:
        self.assertIn("release.check", METHODS)
        main = (ROOT / "desktop" / "main.cjs").read_text(encoding="utf-8")
        listed = main[main.index("const KIT_OPS"):]
        listed = listed[:listed.index("]);")]
        self.assertEqual({name for name in METHODS if f"'{name}'" in listed}, METHODS - {"release.check"})


if __name__ == "__main__":
    unittest.main()
