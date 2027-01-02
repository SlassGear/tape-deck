"""The FFmpeg that ships with the desktop app, next to its Python: `studio/ffmpeg/bin` beside `studio/source`."""
import os
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[2] / "ffmpeg" / "bin"


def use_bundled_tools(folder: Path = FOLDER) -> None:
    """Put it first on PATH for this process and its children. A checkout has none and keeps using the system's.

    First, so that an old or reduced ffmpeg elsewhere on the computer cannot break a function that works in our tests.
    """
    if folder.is_dir():
        os.environ["PATH"] = os.pathsep.join(filter(None, (str(folder), os.environ.get("PATH", ""))))
