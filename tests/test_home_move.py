"""One-time move of ACE Music Studio's ~/.ace-music-studio to ~/.tape-deck."""

from __future__ import annotations

import contextlib
import io
import json
import multiprocessing
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tape_deck import home_move  # noqa: E402
from tape_deck.client import AceMusicManager, ProjectPaths  # noqa: E402
from tape_deck.constants import default_studio_home  # noqa: E402

CAN_SYMLINK = os.name != "nt"


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _make_old_home(user_home: Path) -> Path:
    """Lay out the state ACE Music Studio 0.1.0 leaves behind, with absolute paths inside."""
    old = user_home / ".ace-music-studio"
    _write(old / "models" / "dit" / "model.safetensors", "weights")
    _write(old / "studio_settings.json", json.dumps({"models_dir": str(old / "models"), "sheetsage2_dir": "/opt/sheetsage"}))
    _write(
        old / "tracks_index.json",
        json.dumps([{"id": "t1", "audio_path": str(old / "outputs" / "tracks" / "a.mp3"), "title": "keep me"}]),
    )
    _write(old / "outputs" / "tracks" / "a.mp3", "mp3")
    _write(old / "outputs" / "tracks" / "a.json", json.dumps({"output_path": str(old / "outputs" / "tracks" / "a.mp3")}))
    _write(old / ".config" / "acemusic" / "settings.json", json.dumps({"models": str(old / "models")}))
    runtime = old / ".runtime"
    base = runtime / "python" / "cpython-3.13.0-linux"
    # Stands in for the interpreter: the move checks that the runtime still starts.
    os.chmod(_write(base / "bin" / "python3.13", "#!/bin/sh\nexit 0\n"), 0o755)
    venv = runtime / "abc123" / "venv"
    _write(venv / "pyvenv.cfg", f"home = {runtime / 'python' / 'cpython-3.13-linux' / 'bin'}\nversion_info = 3.13\n")
    _write(venv / "bin" / "fastapi", f"#!{venv / 'bin' / 'python'}\nimport sys\n")
    _write(venv / "lib" / "python3.13" / "site-packages" / "pkg" / "RECORD", str(old))
    if CAN_SYMLINK:
        os.symlink(base, runtime / "python" / "cpython-3.13-linux")
        os.symlink(runtime / "python" / "cpython-3.13-linux" / "bin" / "python3.13", venv / "bin" / "python")
    _write(old / "bin" / "acemusic", "engine")
    return old


class HomeMoveTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="tape-deck-home-move-")
        self.addCleanup(tmp.cleanup)
        self.user_home = Path(tmp.name).resolve()
        env = {k: v for k, v in os.environ.items() if k != "TAPE_DECK_HOME"}
        patcher = mock.patch.dict(os.environ, env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        notice_patch = mock.patch("tape_deck.constants._NOTICE_SHOWN", False)
        notice_patch.start()
        self.addCleanup(notice_patch.stop)
        delay_patch = mock.patch("tape_deck.home_move._RENAME_RETRY_DELAY", 0)
        delay_patch.start()
        self.addCleanup(delay_patch.stop)

    def resolve(self) -> tuple[Path, str]:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            home = default_studio_home(repo_root=None, user_home=self.user_home)
        return home, err.getvalue()

    def test_fresh_install_uses_tape_deck_folder(self) -> None:
        home, err = self.resolve()
        self.assertEqual(home, self.user_home / ".tape-deck")
        self.assertEqual(err, "")
        self.assertFalse((self.user_home / ".ace-music-studio").exists())

    def test_old_folder_is_moved_and_paths_inside_are_rewritten(self) -> None:
        old = _make_old_home(self.user_home)
        new = self.user_home / ".tape-deck"

        home, err = self.resolve()

        self.assertEqual(home, new)
        self.assertEqual(err, "")
        self.assertFalse(os.path.lexists(old))
        self.assertEqual((new / "models" / "dit" / "model.safetensors").read_text(encoding="utf-8"), "weights")
        self.assertFalse((new / home_move.MOVE_MARKER).exists())

        settings = json.loads((new / "studio_settings.json").read_text(encoding="utf-8"))
        self.assertEqual(settings, {"models_dir": str(new / "models"), "sheetsage2_dir": "/opt/sheetsage"})
        tracks = json.loads((new / "tracks_index.json").read_text(encoding="utf-8"))
        self.assertEqual(tracks[0]["audio_path"], str(new / "outputs" / "tracks" / "a.mp3"))
        self.assertEqual(tracks[0]["title"], "keep me")
        sidecar = json.loads((new / "outputs" / "tracks" / "a.json").read_text(encoding="utf-8"))
        self.assertEqual(sidecar["output_path"], str(new / "outputs" / "tracks" / "a.mp3"))
        engine = json.loads((new / ".config" / "acemusic" / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(engine["models"], str(new / "models"))

        venv = new / ".runtime" / "abc123" / "venv"
        cfg = (venv / "pyvenv.cfg").read_text(encoding="utf-8")
        self.assertIn(f"home = {new / '.runtime' / 'python' / 'cpython-3.13-linux' / 'bin'}\n", cfg)
        self.assertEqual((venv / "bin" / "fastapi").read_text(encoding="utf-8").splitlines()[0], f"#!{venv / 'bin' / 'python'}")
        # Package trees are left alone.
        self.assertEqual((venv / "lib" / "python3.13" / "site-packages" / "pkg" / "RECORD").read_text(encoding="utf-8"), str(old))
        if CAN_SYMLINK:
            self.assertEqual(os.readlink(venv / "bin" / "python"), str(new / ".runtime" / "python" / "cpython-3.13-linux" / "bin" / "python3.13"))
            self.assertTrue((venv / "bin" / "python").is_file())
        for leftover in new.rglob("*.tape-deck-move.tmp"):
            self.fail(f"temporary file left behind: {leftover}")

        # Later starts neither move nor rewrite anything again.
        before = (new / "studio_settings.json").stat().st_mtime_ns
        self.assertEqual(self.resolve(), (new, ""))
        self.assertEqual((new / "studio_settings.json").stat().st_mtime_ns, before)

    def test_empty_new_folder_does_not_block_the_move(self) -> None:
        _make_old_home(self.user_home)
        (self.user_home / ".tape-deck").mkdir()
        home, _err = self.resolve()
        self.assertTrue((home / "models" / "dit" / "model.safetensors").is_file())
        self.assertFalse((self.user_home / ".ace-music-studio").exists())

    def test_both_folders_are_kept_and_the_new_one_is_used(self) -> None:
        old = _make_old_home(self.user_home)
        new = self.user_home / ".tape-deck"
        _write(new / "studio_settings.json", "{}")
        old_settings = (old / "studio_settings.json").read_text(encoding="utf-8")

        home, err = self.resolve()

        self.assertEqual(home, new)
        self.assertIn(str(old), err)
        self.assertIn("no longer read", err)
        self.assertEqual((old / "studio_settings.json").read_text(encoding="utf-8"), old_settings)
        self.assertEqual((new / "studio_settings.json").read_text(encoding="utf-8"), "{}")
        self.assertFalse((old / home_move.MOVE_MARKER).exists())
        self.assertFalse((new / "models").exists())
        # The notice is printed once per process.
        self.assertEqual(self.resolve()[1], "")

    def test_failed_rename_changes_nothing_and_stops_start(self) -> None:
        old = _make_old_home(self.user_home)
        (self.user_home / ".tape-deck").mkdir()
        before = sorted(str(p.relative_to(old)) for p in old.rglob("*"))
        with mock.patch("tape_deck.home_move.os.rename", side_effect=PermissionError("in use")):
            with self.assertRaisesRegex(home_move.HomeMoveError, "in use"):
                self.resolve()
        self.assertEqual(sorted(str(p.relative_to(old)) for p in old.rglob("*")), before)
        self.assertFalse((old / home_move.MOVE_MARKER).exists())
        # Nothing was created beside it, so the next start tries the move again.
        self.assertFalse((self.user_home / ".tape-deck").exists())
        home, _err = self.resolve()
        self.assertTrue((home / "models" / "dit" / "model.safetensors").is_file())

    def test_empty_new_folder_that_cannot_be_replaced_fails_the_move(self) -> None:
        old = _make_old_home(self.user_home)
        (self.user_home / ".tape-deck").mkdir()
        with mock.patch("pathlib.Path.rmdir", side_effect=PermissionError("read-only")):
            with self.assertRaisesRegex(home_move.HomeMoveError, "read-only"):
                self.resolve()
        self.assertTrue((old / "models" / "dit" / "model.safetensors").is_file())

    def test_cli_refuses_to_start_when_the_move_fails(self) -> None:
        from tape_deck import cli

        _make_old_home(self.user_home)
        err = io.StringIO()
        with mock.patch("pathlib.Path.home", return_value=self.user_home), mock.patch(
            "tape_deck.home_move.os.rename", side_effect=PermissionError("in use")
        ), mock.patch(
            "tape_deck.client.default_studio_home",
            side_effect=lambda _repo=None, **kw: default_studio_home(repo_root=None, **kw),
        ), contextlib.redirect_stderr(err):
            code = cli.main(["presets"])
        self.assertEqual(code, 1)
        self.assertIn("Could not move", err.getvalue())

    def test_explicit_home_skips_the_move(self) -> None:
        old = _make_old_home(self.user_home)
        explicit = self.user_home / "custom"
        with mock.patch.dict(os.environ, {"TAPE_DECK_HOME": str(explicit)}):
            home, _err = self.resolve()
        self.assertEqual(home, explicit)
        self.assertTrue(old.is_dir())
        self.assertFalse((self.user_home / ".tape-deck").exists())

    def test_rewrite_cut_short_is_finished_at_next_start(self) -> None:
        old = _make_old_home(self.user_home)
        new = self.user_home / ".tape-deck"
        with mock.patch("tape_deck.home_move._rewrite_runtime", side_effect=OSError("disk full")):
            _home, err = self.resolve()
        self.assertIn("disk full", err)
        self.assertTrue((new / home_move.MOVE_MARKER).is_file())
        self.assertIn(str(old), (new / ".runtime" / "abc123" / "venv" / "pyvenv.cfg").read_text(encoding="utf-8"))

        home_move.finish_move(new, self.user_home)

        self.assertFalse((new / home_move.MOVE_MARKER).exists())
        self.assertNotIn(str(old), (new / ".runtime" / "abc123" / "venv" / "pyvenv.cfg").read_text(encoding="utf-8"))

    @unittest.skipUnless(CAN_SYMLINK, "symlinks")
    def test_symlinked_old_folder_is_renamed_not_copied(self) -> None:
        elsewhere = self.user_home / "big-disk" / "ace"
        _write(elsewhere / "models" / "dit" / "model.safetensors", "weights")
        _write(elsewhere / "studio_settings.json", json.dumps({"models_dir": str(self.user_home / ".ace-music-studio" / "models")}))
        os.symlink(elsewhere, self.user_home / ".ace-music-studio")

        home, _err = self.resolve()

        link = self.user_home / ".tape-deck"
        self.assertTrue(link.is_symlink())
        self.assertEqual(Path(os.readlink(link)), elsewhere)
        self.assertEqual(home, elsewhere)
        settings = json.loads((elsewhere / "studio_settings.json").read_text(encoding="utf-8"))
        self.assertEqual(settings["models_dir"], str(link / "models"))

    @unittest.skipUnless(os.name == "posix", "file modes")
    def test_rewritten_files_keep_their_mode(self) -> None:
        old = _make_old_home(self.user_home)
        os.chmod(old / "studio_settings.json", 0o600)
        home, _err = self.resolve()
        self.assertEqual(stat.S_IMODE((home / "studio_settings.json").stat().st_mode), 0o600)
        self.assertIn(str(home), (home / "studio_settings.json").read_text(encoding="utf-8"))

    def test_marker_another_start_is_reading_does_not_stop_the_retry(self) -> None:
        # Windows refuses to delete a file that another process has open.
        old = _make_old_home(self.user_home)
        real_rename, real_unlink = os.rename, Path.unlink
        refused = {"rename": 0, "unlink": 0}

        def rename(src, dst):
            if Path(src) == old and not refused["rename"]:
                refused["rename"] += 1
                raise PermissionError(5, "Access is denied")
            return real_rename(src, dst)

        def unlink(path, missing_ok=False):
            if path == old / home_move.MOVE_MARKER:
                refused["unlink"] += 1
                raise PermissionError(32, "in use by another process")
            return real_unlink(path, missing_ok=missing_ok)

        with mock.patch("tape_deck.home_move.os.rename", rename), mock.patch.object(Path, "unlink", unlink):
            home, _err = self.resolve()

        self.assertEqual(refused, {"rename": 1, "unlink": 1})
        self.assertEqual(home, self.user_home / ".tape-deck")
        self.assertFalse(old.exists())
        self.assertFalse((home / home_move.MOVE_MARKER).exists())
        self.assertEqual(json.loads((home / "studio_settings.json").read_text(encoding="utf-8"))["models_dir"], str(home / "models"))

    def test_failed_start_keeps_a_marker_another_start_wrote(self) -> None:
        old = _make_old_home(self.user_home)
        theirs = {"from": [str(old)], "nonce": "someone-else"}

        def rename_after_another_start_wrote(_src, _dst):
            (old / home_move.MOVE_MARKER).write_text(json.dumps(theirs), encoding="utf-8")
            raise PermissionError("in use")

        with mock.patch("tape_deck.home_move.os.rename", side_effect=rename_after_another_start_wrote):
            status, _detail = home_move.move_old_home(self.user_home)
        self.assertEqual(status, home_move.FAILED)
        self.assertEqual(json.loads((old / home_move.MOVE_MARKER).read_text(encoding="utf-8")), theirs)

    def test_marker_removed_by_a_racing_start_is_restored(self) -> None:
        old = _make_old_home(self.user_home)
        new = self.user_home / ".tape-deck"
        real_rename = os.rename

        def racing_start_drops_its_marker_first(src, dst):
            (Path(src) / home_move.MOVE_MARKER).unlink()
            real_rename(src, dst)

        with mock.patch("tape_deck.home_move.os.rename", side_effect=racing_start_drops_its_marker_first):
            status, _detail = home_move.move_old_home(self.user_home)
        self.assertEqual(status, home_move.MOVED)
        self.assertIn(str(old), json.loads((new / home_move.MOVE_MARKER).read_text(encoding="utf-8"))["from"])

    def test_start_that_loses_the_rename_uses_the_moved_folder(self) -> None:
        old = _make_old_home(self.user_home)
        new = self.user_home / ".tape-deck"
        real_rename = os.rename

        def another_start_renames_first(src, dst):
            real_rename(src, dst)
            raise FileNotFoundError(2, "No such file or directory", str(src))

        with mock.patch("tape_deck.home_move.os.rename", side_effect=another_start_renames_first):
            home, err = self.resolve()
        self.assertEqual((home, err), (new, ""))
        self.assertFalse(old.exists())
        self.assertFalse((new / home_move.MOVE_MARKER).exists())
        self.assertEqual(json.loads((new / "studio_settings.json").read_text(encoding="utf-8"))["models_dir"], str(new / "models"))

    def test_concurrent_starts_move_once(self) -> None:
        ctx = multiprocessing.get_context("spawn")
        for round_no in range(4):
            user_home = self.user_home / f"round{round_no}"
            old = _make_old_home(user_home)
            new = user_home / ".tape-deck"
            barrier = ctx.Barrier(4)
            results = ctx.Queue()
            procs = [ctx.Process(target=_start_concurrently, args=(str(user_home), barrier, results)) for _ in range(4)]
            for proc in procs:
                proc.start()
            for proc in procs:
                proc.join(60)
                self.assertEqual(proc.exitcode, 0)
            statuses = sorted(results.get(timeout=5) for _ in procs)
            results.close()
            self.assertNotIn(home_move.FAILED, statuses, statuses)
            if os.name != "nt":
                # Windows renames through a handle, so a start that opened the folder just before
                # another moved it "renames" it again to its new name and reports moved as well.
                self.assertEqual(statuses.count(home_move.MOVED), 1, statuses)
            self.assertFalse(old.exists())
            self.assertFalse((new / home_move.MOVE_MARKER).exists())
            self.assertEqual(json.loads((new / "studio_settings.json").read_text(encoding="utf-8"))["models_dir"], str(new / "models"))
            self.assertNotIn(str(old), (new / ".runtime" / "abc123" / "venv" / "pyvenv.cfg").read_text(encoding="utf-8"))
            self.assertEqual(list(new.rglob("*.tape-deck-move.tmp")), [])
            home_move.finish_move(new, user_home)  # the next start
            self.assertFalse((new / home_move.LOCK_FILE).exists())

    def test_folder_moved_by_hand_is_rewritten(self) -> None:
        old = _make_old_home(self.user_home)
        new = self.user_home / ".tape-deck"
        os.rename(old, new)

        home, _err = self.resolve()

        self.assertEqual(home, new)
        self.assertEqual(json.loads((new / "studio_settings.json").read_text(encoding="utf-8"))["models_dir"], str(new / "models"))
        self.assertEqual(json.loads((new / ".config" / "acemusic" / "settings.json").read_text(encoding="utf-8"))["models"], str(new / "models"))
        self.assertNotIn(str(old), (new / ".runtime" / "abc123" / "venv" / "pyvenv.cfg").read_text(encoding="utf-8"))
        if CAN_SYMLINK:
            self.assertTrue((new / ".runtime" / "abc123" / "venv" / "bin" / "python").is_file())

    def test_hand_move_check_settles_after_one_rewrite(self) -> None:
        old = _make_old_home(self.user_home)
        new = self.user_home / ".tape-deck"
        settings = json.loads((old / "studio_settings.json").read_text(encoding="utf-8"))
        # Names the old folder, but not as a path the rewrite would change.
        settings["note"] = f"copied from {old / 'x'}"
        _write(old / "studio_settings.json", json.dumps(settings))
        os.rename(old, new)

        with contextlib.redirect_stderr(io.StringIO()):
            home_move.finish_move(new, self.user_home)
        self.assertEqual(json.loads((new / "studio_settings.json").read_text(encoding="utf-8"))["models_dir"], str(new / "models"))
        with mock.patch("tape_deck.home_move._rewrite_all") as rewrite, mock.patch("tape_deck.home_move._exclusive") as lock:
            home_move.finish_move(new, self.user_home)
        rewrite.assert_not_called()
        lock.assert_not_called()

    def test_folder_other_than_the_default_is_not_rewritten(self) -> None:
        old = _make_old_home(self.user_home)
        elsewhere = self.user_home / "chosen"
        os.rename(old, elsewhere)
        _write(elsewhere / home_move.MOVE_MARKER, json.dumps({"from": [str(old)]}))
        before = (elsewhere / "studio_settings.json").read_text(encoding="utf-8")

        home_move.finish_move(elsewhere, self.user_home)

        self.assertTrue((elsewhere / home_move.MOVE_MARKER).is_file())
        self.assertEqual((elsewhere / "studio_settings.json").read_text(encoding="utf-8"), before)

    def test_paths_to_an_old_folder_that_still_exists_are_left_alone(self) -> None:
        old = _make_old_home(self.user_home)
        new = self.user_home / ".tape-deck"
        _write(new / "studio_settings.json", json.dumps({"models_dir": str(old / "models")}))

        self.resolve()
        self.assertEqual(json.loads((new / "studio_settings.json").read_text(encoding="utf-8"))["models_dir"], str(old / "models"))

    @unittest.skipUnless(CAN_SYMLINK, "symlinked interpreter")
    def test_runtime_that_no_longer_starts_must_be_deployed_again(self) -> None:
        old = _make_old_home(self.user_home)
        (old / ".runtime" / "python" / "cpython-3.13.0-linux" / "bin" / "python3.13").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")

        home, err = self.resolve()

        self.assertIn("deploy it again", err)
        runtime = home / ".runtime"
        self.assertTrue((runtime / home_move.RUNTIME_BROKEN_FLAG).is_file())
        mgr = AceMusicManager(paths=ProjectPaths.discover(home))
        self.assertTrue(mgr.runtime_broken())
        self.assertIsNone(mgr.detect_runtime_python())

        with mock.patch.object(AceMusicManager, "run_native", return_value=mock.Mock(returncode=0)) as run_native, contextlib.redirect_stderr(io.StringIO()):
            mgr.setup_runtime()
        run_native.assert_called_once()
        self.assertFalse((runtime / "abc123" / "venv").exists())
        self.assertFalse((runtime / home_move.RUNTIME_BROKEN_FLAG).exists())
        self.assertFalse(mgr.runtime_broken())

    @unittest.skipUnless(os.name == "nt", "junctions are Windows-only")
    def test_windows_junctions_point_into_the_moved_folder(self) -> None:
        import _winapi

        old = _make_old_home(self.user_home)
        python_dir = old / ".runtime" / "python"
        junction = python_dir / "cpython-3.13-windows"
        _winapi.CreateJunction(str(python_dir / "cpython-3.13.0-linux"), str(junction))
        new = self.user_home / ".tape-deck"

        self.resolve()

        moved = new / ".runtime" / "python" / "cpython-3.13-windows"
        self.assertTrue(home_move._is_junction(moved))
        self.assertEqual(
            os.path.normcase(home_move._plain_path(os.readlink(moved))),
            os.path.normcase(str(new / ".runtime" / "python" / "cpython-3.13.0-linux")),
        )
        self.assertTrue((moved / "bin" / "python3.13").is_file())


class OldOfflineBundleTests(unittest.TestCase):
    def test_bundle_from_ace_music_studio_asks_for_the_new_one(self) -> None:
        from tape_deck.client import AceMusicError
        from tape_deck.worker import StudioWorker

        with tempfile.TemporaryDirectory(prefix="tape-deck-old-bundle-") as tmp:
            manifest = _write(Path(tmp) / "ace-offline" / "ace-offline-v0.1.0-windows-x64.json", json.dumps({"schema": "ace-offline-bundle", "schema_version": 1}))
            worker = StudioWorker(home_dir=Path(tmp) / "home", bundled_showcase_dir=ROOT / "examples" / "showcase", fixture_mode=True)
            with self.assertRaisesRegex(AceMusicError, r"ACE Music Studio 0\.1\.0.*Download a Tape Deck offline bundle \(0\.2\.0 or newer\)"):
                worker.handle("setup.importOfflineBundle", {"manifest_path": str(manifest)})


def _start_concurrently(user_home: str, barrier, results) -> None:
    home = Path(user_home)
    barrier.wait()
    status, _detail = home_move.move_old_home(home)
    if status != home_move.FAILED:
        home_move.finish_move(home / home_move.HOME_NAME, home)
    results.put(status)


if __name__ == "__main__":
    unittest.main()
