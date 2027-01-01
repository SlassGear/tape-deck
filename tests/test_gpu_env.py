"""The GPU environment: which addresses it is installed from, and what happens when one of them does not work."""

from __future__ import annotations

import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tape_deck import gpu_env, kit_store
from tape_deck.client import AceMusicManager, EngineBusy, ProjectPaths

LOCK = """wheels = [
  { url = "https://files.pythonhosted.org/packages/ab/cd/numpy-2.whl", hash = "sha256:1" },
  { url = "https://download-r2.pytorch.org/whl/cu130/torch-2.14.0%2Bcu130.whl", hash = "sha256:2" },
  { url = "https://download.pytorch.org/whl/cu130/torchaudio.whl", hash = "sha256:3" },
  { url = "https://github.com/aivrar/vllm-windows-build/releases/download/v0.33.0-win-cu130/vllm.whl", hash = "sha256:4" },
]
"""
# What acemusic 0.4.1 does in `setup`, and a uv that only works with the sources in $GOOD.
ENGINE = """#!/bin/sh
r="$ACEMUSIC_RUNTIME_DIR/rev"
[ -f "$NO_GPU" ] && { echo "Automatic setup installs the NVIDIA CUDA environment, but no GPU was found" >&2; exit 1; }
[ -f "$r/ready" ] && exit 0
[ -f "$r/venv/bin/python" ] && { echo restored; : > "$r/ready"; exit 0; }
[ -x "$ACEMUSIC_UV" ] || { echo "Error: ACEMUSIC_UV must point to uv 0.13.12 or newer" >&2; exit 1; }
mkdir -p "$r/project"; cp "$LOCK" "$r/project/uv.lock"
echo "Preparing Python 3.13 and the inference dependencies…"
[ -n "$UV_OFFLINE" ] || echo "the engine downloads by itself" >> "$LOG"
echo "error: offline" >&2; exit 2
"""
UV = """#!/bin/sh
case "$*" in
  *--no-install-project*) ;;
  *--offline*--no-build-isolation-package*acemusic*) echo "$*" >> "$LOG.engine"; exit 0;;
  *) echo "a build could take any setuptools" >> "$LOG";;
esac
echo "$* | $UV_DEFAULT_INDEX | $UV_PYTHON_INSTALL_MIRROR" >> "$LOG"
[ -n "$SLOW" ] && exec sleep 30
grep -q "$GOOD" uv.lock || { echo "Downloading numpy"; echo "error: Failed to fetch numpy" ; exit 2; }
mkdir -p "$UV_PROJECT_ENVIRONMENT/bin"; printf '#!/bin/sh\nexit 0\n' > "$UV_PROJECT_ENVIRONMENT/bin/python"; chmod +x "$UV_PROJECT_ENVIRONMENT/bin/python"
"""


class RouteTest(unittest.TestCase):
    def test_nothing_foreign_is_left_on_the_chinese_routes(self) -> None:
        for choice in ("tsinghua", "aliyun"):
            for route in gpu_env.routes(choice)[:2]:
                text = gpu_env.reroute(LOCK, route)
                for host in ("pythonhosted.org", "pytorch.org/whl", "github.com"):
                    self.assertNotIn(host, text)
                self.assertEqual(text.count("sha256:"), 4)
                for address in (route.index, route.python):
                    self.assertRegex(address, r"^https://[^/]+\.(cn|com)/")
                self.assertIn("/cu130/torch-2.14.0%2Bcu130.whl", text)

    def test_order(self) -> None:
        self.assertEqual(gpu_env.reroute(LOCK, gpu_env.routes("default")[0]), LOCK)
        self.assertEqual(gpu_env.reroute(LOCK, gpu_env.routes("tsinghua")[-1]), LOCK)
        own = gpu_env.routes("https://pypi.example.com/simple")
        self.assertEqual(own[0].index, "https://pypi.example.com/simple")
        self.assertEqual(len(own), 4)


@unittest.skipIf(os.name == "nt", "shell scripts stand in for the programs")
class PrepareTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.manager = AceMusicManager(paths=ProjectPaths.discover(root=self.tmp / "home"))
        self.manager.paths.ensure_dirs()
        self.program(self.manager.paths.acemusic_bin, ENGINE)
        self.uv = self.program(self.tmp / "kit" / "uv-x86_64-unknown-linux-gnu" / "uv", UV)
        (self.tmp / "lock").write_text(LOCK, encoding="utf-8")
        self.log = self.tmp / "log"
        self.log.touch()
        self.revision = self.manager.paths.runtime_dir / "rev"
        self.said: list[str] = []
        env = {
            "HOME": str(self.tmp), "PATH": os.environ["PATH"], "LOCK": str(self.tmp / "lock"), "LOG": str(self.log), "GOOD": "tuna",
            "NO_GPU": str(self.tmp / "no-gpu"),
        }
        self.installed = mock.Mock()
        for patch in (
            mock.patch.dict(os.environ, env, clear=True),
            mock.patch.object(kit_store, "install", self.installed),
            mock.patch.object(kit_store, "kit", lambda: SimpleNamespace(path=lambda _ident: self.tmp / "kit")),
            mock.patch.object(gpu_env, "_broken", lambda _manager: self.broken),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.broken: Path | None = None

    @staticmethod
    def program(path: Path, text: str) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        path.chmod(0o755)
        return path

    def setup_runtime(self, **options: object) -> None:
        self.manager.setup_runtime(pypi_mirror="tsinghua", progress_cb=self.said.append, **options)

    def runs(self) -> list[str]:
        return self.log.read_text(encoding="utf-8").splitlines()

    def test_installs_from_the_mirror_and_the_engine_accepts_it(self) -> None:
        self.setup_runtime()
        self.assertTrue((self.revision / "ready").is_file())
        self.assertEqual(len(self.runs()), 1, self.runs())
        self.assertIn("sync --python 3.13 --managed-python --no-dev --no-editable --frozen --extra pytorch --extra vllm --no-install-project | https://pypi.tuna", self.runs()[0])
        self.assertEqual((self.revision / "project" / "uv.lock").read_text(encoding="utf-8"), LOCK)
        self.installed.assert_called_once()

        # A second time nothing is fetched, not even uv.
        self.setup_runtime()
        self.assertEqual(len(self.runs()), 1)
        self.installed.assert_called_once()

    def test_goes_on_to_the_next_source(self) -> None:
        os.environ["GOOD"] = "files.pythonhosted.org"
        self.setup_runtime()
        self.assertEqual(len(self.runs()), 3)
        self.assertTrue((self.revision / "ready").is_file())
        self.assertIn("Tsinghua / Aliyun did not work: error: Failed to fetch numpy", self.said)

    def test_says_what_went_wrong_when_no_source_works(self) -> None:
        os.environ["GOOD"] = "nowhere"
        with self.assertRaisesRegex(RuntimeError, "Failed to fetch numpy"):
            self.setup_runtime()
        self.assertEqual((self.revision / "project" / "uv.lock").read_text(encoding="utf-8"), LOCK)
        self.assertFalse((self.revision / "ready").exists())

    def test_without_a_graphics_card_nothing_is_fetched(self) -> None:
        (self.tmp / "no-gpu").touch()
        with self.assertRaisesRegex(RuntimeError, "no GPU was found"):
            self.setup_runtime()
        self.installed.assert_not_called()

    def test_can_be_cancelled(self) -> None:
        os.environ["SLOW"] = "1"
        began = time.monotonic()
        with self.assertRaises(InterruptedError):
            self.setup_runtime(cancelled=lambda: bool(self.runs()))
        self.assertLess(time.monotonic() - began, 10)
        self.assertEqual((self.revision / "project" / "uv.lock").read_text(encoding="utf-8"), LOCK)

    def test_repair_replaces_only_what_does_not_work(self) -> None:
        self.setup_runtime()
        self.setup_runtime(repair=True)
        self.assertEqual(len(self.runs()), 1)
        self.broken = self.revision / "ready"
        self.setup_runtime(repair=True)
        self.assertEqual(len(self.runs()), 2, self.said)
        self.assertIn("--reinstall", self.runs()[1])
        self.assertTrue((self.revision / "ready").is_file())

    def test_a_repair_that_was_stopped_is_taken_up_again(self) -> None:
        self.setup_runtime()
        self.broken = self.revision / "ready"
        os.environ["GOOD"] = "nowhere"
        with self.assertRaises(RuntimeError):
            self.setup_runtime(repair=True)
        os.environ["GOOD"] = "tuna"
        # The engine accepts its part again, and only the mark tells that PyTorch is still broken.
        self.setup_runtime()
        self.assertIn("--reinstall", self.runs()[-1])
        self.broken = None
        before = len(self.runs())
        self.setup_runtime()
        self.assertEqual(len(self.runs()), before)
        self.assertFalse((self.manager.paths.runtime_dir / gpu_env.REINSTALL).exists())

    def test_one_at_a_time_and_no_engine_meanwhile(self) -> None:
        with gpu_env.working:
            for start in (self.setup_runtime, self.manager.start_service):
                with self.assertRaises(EngineBusy):
                    start()
        self.assertEqual(self.runs(), [])

    def test_an_environment_that_an_earlier_version_finished_is_taken_over(self) -> None:
        self.program(self.revision / "venv" / "bin" / "python", "#!/bin/sh\n")
        gpu_env.adopt(self.manager)
        self.assertIsNotNone(self.manager.detect_runtime_python())
        self.assertEqual(self.runs(), [])

    def test_half_an_environment_is_not_ready(self) -> None:
        self.setup_runtime()
        self.assertIsNotNone(self.manager.detect_runtime_python())
        (self.revision / "ready").unlink()
        self.assertIsNone(self.manager.detect_runtime_python())


class BrokenTest(unittest.TestCase):
    def test_the_environment_of_the_user_is_not_touched(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            python = root / "mine" / "venv" / "bin" / "python"
            python.parent.mkdir(parents=True)
            python.write_text("")
            (root / "mine" / "ready").touch()
            manager = SimpleNamespace(paths=SimpleNamespace(runtime_dir=root / "runtime"), detect_runtime_python=lambda: python)
            self.assertIsNone(gpu_env._broken(manager))

    @unittest.skipIf(os.name == "nt", "a shell script stands in for Python")
    def test_only_the_environment_for_nvidia_cards_is_installed_again(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            runtime = Path(tmp).resolve()
            python = PrepareTest.program(runtime / "rev" / "venv" / "bin" / "python", "#!/bin/sh\nexit 1\n")
            ready = runtime / "rev" / "ready"
            ready.touch()
            manager = SimpleNamespace(paths=SimpleNamespace(runtime_dir=runtime), detect_runtime_python=lambda: python)
            self.assertEqual(gpu_env._broken(manager), ready)  # Even pyvenv.cfg is gone.
            config = python.parents[1] / "pyvenv.cfg"
            config.write_text("uv = 0.13.13\nversion_info = 3.13.18\n")
            self.assertEqual(gpu_env._broken(manager), ready)
            config.write_text("uv = 0.13.13\nversion_info = 3.14.1\n")
            self.assertIsNone(gpu_env._broken(manager))


class HubTest(unittest.TestCase):
    def test_every_hub_is_tried_and_the_engine_names_the_repository(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ):
            for name in ("HF_ENDPOINT", "ACEMUSIC_MODEL_REPOSITORY"):
                os.environ.pop(name, None)
            manager = AceMusicManager(paths=ProjectPaths.discover(root=Path(tmp).resolve()))
            # It is called ACEMusic on ModelScope; naming Hugging Face's ACE-Music there answered 404.
            self.assertNotIn("ACEMUSIC_MODEL_REPOSITORY", manager.build_env())
            failure = subprocess.CalledProcessError(1, "acemusic")
            with mock.patch.object(manager, "run_native", side_effect=[failure, None]) as run:
                manager.download_models(source="huggingface", precision="int4", progress_cb=lambda _text: None)
            tried = [(call.args[0][call.args[0].index("--source") + 1], call.kwargs["extra_env"].get("HF_ENDPOINT")) for call in run.call_args_list]
            self.assertEqual(tried, [("huggingface", None), ("modelscope", None)])
            # The engine knows the hashes of these itself, so a mirror may serve them too.
            with mock.patch.object(manager, "run_native", side_effect=[failure, None]) as run:
                manager.paths.models_dir.mkdir(parents=True, exist_ok=True)
                manager.install_audio_encoder(source="auto", progress_cb=lambda _text: None)
            tried = [call.kwargs["extra_env"].get("HF_ENDPOINT") for call in run.call_args_list[:2]]
            self.assertEqual(tried, ["https://hf-mirror.com", None])


if __name__ == "__main__":
    unittest.main()
