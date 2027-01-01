"""Install the real engine and its GPU environment into an empty folder, as the button in the app does (several GB).

Usage: python scripts/check_gpu_environment.py FOLDER [tsinghua|aliyun|default]
"""

import os
import sys
import time
from pathlib import Path

folder = Path(sys.argv[1]).resolve()
folder.mkdir(parents=True)  # Never in a folder that is already in use.
os.environ.update(HOME=str(folder), SLASSGEAR_HOME=str(folder / "slassgear"), TAPE_DECK_HOME=str(folder / "data"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tape_deck import kit_service  # noqa: E402
from tape_deck.client import AceMusicManager, ProjectPaths  # noqa: E402

started = time.time()


def say(message: object) -> None:
    print(f"{time.time() - started:7.1f} {message}", flush=True)


manager = AceMusicManager(paths=ProjectPaths.discover(root=folder / "data"))
manager.paths.ensure_dirs()
kit_service.fetch(manager, "install", "engine", progress=lambda step: None)
say("The engine program is installed")
manager.setup_runtime(pypi_mirror=(sys.argv[2:] or ["tsinghua"])[0], repair=True, progress_cb=say)
python = manager.detect_runtime_python()
if python is None:
    sys.exit("The engine does not see the environment")
changed = python.stat().st_mtime_ns
again: list[str] = []
manager.setup_runtime(repair=True, progress_cb=again.append)
if python.stat().st_mtime_ns != changed or any("Downloading" in line for line in again):
    sys.exit(f"The second run installed it again: {again}")
say(f"Ready: {python}")
