"""One-time move of ACE Music Studio's ~/.ace-music-studio to ~/.tape-deck."""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tape_deck import home_move  # noqa: E402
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
    _write(base / "bin" / "python3.13", "#!/bin/sh\n")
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

    def test_cli_refuses_to_start_when_the_move_fails(self) -> None:
        from tape_deck import cli

        _make_old_home(self.user_home)
        err = io.StringIO()
        with mock.patch("pathlib.Path.home", return_value=self.user_home), mock.patch(
            "tape_deck.home_move.os.rename", side_effect=PermissionError("in use")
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

        home_move.finish_move(new)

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


if __name__ == "__main__":
    unittest.main()
